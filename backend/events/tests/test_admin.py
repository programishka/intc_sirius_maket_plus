from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.contrib.admin.utils import quote as admin_quote
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase

from events.admin import EventAdmin

from events.models import Category, Event

from .test_import import csv_text, event_row, import_text


LIST_URL = "/admin/events/event/"


def change_url(source_id):
    return f"{LIST_URL}{source_id}/change/"


class AdminTestCase(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_superuser("admin", password="admin-password")

    def sign_in(self):
        self.client.force_login(self.staff)


class AdminAccessTests(AdminTestCase):
    def test_guest_and_non_staff_are_sent_to_login(self):
        response = self.client.get(LIST_URL)
        self.assertRedirects(response, f"/admin/login/?next={LIST_URL}")
        visitor = get_user_model().objects.create_user("visitor", password="visitor-password")
        self.client.force_login(visitor)
        self.assertRedirects(self.client.get(LIST_URL), f"/admin/login/?next={LIST_URL}")

    def test_staff_sees_russian_admin(self):
        self.sign_in()
        page = self.client.get("/admin/").content.decode()
        self.assertIn("ИНТЦ «Сириус» · Администрирование", page)
        self.assertIn("Мероприятия", page)
        self.assertIn("Выйти", page)

    def test_event_times_are_moscow_in_admin_only(self):
        import_text(csv_text(event_row("04", start_at_msk="2026-12-03 16:00", end_at_msk="2026-12-03 19:00")))
        api_before = self.client.get("/api/events/04/").json()["starts_at"]
        self.sign_in()
        page = self.client.get(change_url("04")).content.decode()
        self.assertIn('name="starts_at_0" value="03.12.2026"', page)
        self.assertIn('name="starts_at_1" value="16:00:00"', page)
        self.assertEqual(self.client.get("/api/events/04/").json()["starts_at"], api_before)
        self.assertEqual(datetime.fromisoformat(api_before), Event.objects.get(pk="04").starts_at)


def form_data(**overrides):
    data = {
        "source_id": "", "title": "Новая встреча", "direction": "Наука", "event_type": "Встреча",
        "starts_at_0": "10.12.2026", "starts_at_1": "12:00", "ends_at_0": "10.12.2026", "ends_at_1": "14:00",
        "format": "Офлайн", "city": "Сириус", "venue": "Технопарк", "audience": "Все", "access": "Для всех",
        "price_type": "Бесплатно", "event_status": "Запланировано", "registration_status": "Открыта",
        "registration_deadline": "", "registration_url": "", "short_description": "Кратко",
        "description": "Подробно", "description_long": "", "program_demo": "Доклады",
        "source_url": "https://example.org/news/1", "is_demo": "", "images": "", "promo_image": "",
    }
    return data | overrides


class EventFormTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def test_new_event_gets_generated_id_and_reaches_api(self):
        response = self.client.post(f"{LIST_URL}add/", form_data())
        self.assertEqual(response.status_code, 302)
        event = Event.objects.get(title="Новая встреча")
        self.assertRegex(event.source_id, r"^admin-[0-9a-f]{8}$")
        self.assertEqual(event.starts_at.isoformat(), "2026-12-10T09:00:00+00:00")
        self.assertIn(event.source_id, [card["id"] for card in self.client.get("/api/events/").json()])

    def test_typed_id_is_kept_and_read_only_afterwards(self):
        self.client.post(f"{LIST_URL}add/", form_data(source_id="forum-2027"))
        page = self.client.get(change_url("forum-2027"))
        self.assertNotIn("source_id", page.context["adminform"].form.fields)
        self.assertContains(page, "forum-2027")
        self.assertContains(page, "http://localhost:3000/events/forum-2027")

    def test_reserved_characters_in_public_event_link(self):
        self.client.post(f"{LIST_URL}add/", form_data(source_id="форум#1?"))
        page = self.client.get(change_url(admin_quote("форум#1?")))
        self.assertContains(page, "/events/%D1%84%D0%BE%D1%80%D1%83%D0%BC%231%3F")

    def test_path_segments_rejected_at_source_id_field(self):
        for source_id in ("day/1", ".", ".."):
            with self.subTest(source_id=source_id):
                response = self.client.post(f"{LIST_URL}add/", form_data(source_id=source_id))
                self.assertIn("source_id", response.context["adminform"].form.errors)
        self.assertFalse(Event.objects.exists())

    def test_generated_id_collision_retries_without_overwriting(self):
        self.client.post(f"{LIST_URL}add/", form_data(source_id="admin-00000001", title="Первое"))
        with patch("events.admin.secrets.token_hex", side_effect=["00000001", "00000002"]):
            response = self.client.post(f"{LIST_URL}add/", form_data(title="Второе"))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Event.objects.get(pk="admin-00000001").title, "Первое")
        self.assertEqual(Event.objects.get(pk="admin-00000002").title, "Второе")

    def test_end_before_start_is_rejected_at_end_field(self):
        response = self.client.post(f"{LIST_URL}add/", form_data(ends_at_1="11:00"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["adminform"].form.errors["ends_at"], ["Окончание не может быть раньше начала."])
        self.assertFalse(Event.objects.exists())

    def test_images_one_per_line(self):
        lines = "/event-covers/a.webp\n\n  https://example.org/b.jpg  \n"
        expected = ["/event-covers/a.webp", "https://example.org/b.jpg"]
        self.client.post(f"{LIST_URL}add/", form_data(source_id="pics", images=lines))
        self.assertEqual(Event.objects.get(pk="pics").images, expected)
        self.assertEqual(self.client.get("/api/events/pics/").json()["images"], expected)
        self.assertContains(self.client.get(change_url("pics")), "/event-covers/a.webp\nhttps://example.org/b.jpg")

    def test_bad_image_address_is_rejected_and_input_kept(self):
        response = self.client.post(f"{LIST_URL}add/", form_data(images="/ok.webp\n\nftp://x/1.png"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Строка 3", response.context["adminform"].form.errors["images"][0])
        self.assertContains(response, "ftp://x/1.png")
        self.assertFalse(Event.objects.exists())

    def test_move_event_is_visible_in_api(self):
        import_text(csv_text(event_row("04")))
        data = form_data(event_status="Перенесено")
        data.pop("source_id")
        self.assertEqual(self.client.post(change_url("04"), data).status_code, 302)
        event = self.client.get("/api/events/04/").json()
        self.assertEqual(event["event_status"], "Перенесено")
        self.assertEqual(datetime.fromisoformat(event["starts_at"]), datetime.fromisoformat("2026-12-10T12:00:00+03:00"))
        self.assertEqual(datetime.fromisoformat(event["ends_at"]), datetime.fromisoformat("2026-12-10T14:00:00+03:00"))


@skipUnless(connection.vendor == "postgresql", "Проверка параллельных транзакций PostgreSQL")
class ConcurrentEventCreationTests(TransactionTestCase):
    def test_concurrent_manual_id_shows_error_and_keeps_first_event(self):
        staff = get_user_model().objects.create_superuser("organizer")
        clients = [Client(), Client()]
        for client in clients:
            client.force_login(staff)
        ready_to_insert = Barrier(2, timeout=10)
        save_model = EventAdmin.save_model

        def synchronized_save(admin, request, obj, form, change):
            ready_to_insert.wait()
            save_model(admin, request, obj, form, change)

        def submit(client, title):
            try:
                response = client.post(f"{LIST_URL}add/", form_data(source_id="forum", title=title))
                if response.status_code == 200:
                    self.assertContains(response, 'class="form-row errors field-source_id"')
                return response.status_code, title
            finally:
                connections.close_all()

        with patch.object(EventAdmin, "save_model", synchronized_save), ThreadPoolExecutor(2) as pool:
            results = dict(pool.map(submit, clients, ["Первое название", "Второе название"]))
        self.assertEqual(set(results), {200, 302})
        self.assertEqual(Event.objects.get(pk="forum").title, results[302])


class EventListTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        import_text(csv_text(
            event_row("01", title="Хакатон Старт", format="Офлайн", start_at_msk="2026-12-05 10:00", end_at_msk="2026-12-05 18:00"),
            event_row("02", title="Онлайн-хакатон", format="Онлайн", start_at_msk="2026-12-06 10:00", end_at_msk="2026-12-06 18:00"),
            event_row("03", title="Форум", direction="Хакатоны и наука", format="Офлайн",
                      start_at_msk="2027-01-15 10:00", end_at_msk="2027-01-15 18:00"),
            event_row("04", title="Лекторий", format="Офлайн", start_at_msk="2027-01-01 01:30", end_at_msk="2027-01-01 03:00"),
        ))
        self.sign_in()

    def listed(self, **params):
        return [event.pk for event in self.client.get(LIST_URL, params).context["cl"].result_list]

    def test_default_order_is_nearest_first(self):
        self.assertEqual(self.listed(), ["01", "02", "04", "03"])

    def test_format_filter_and_case_insensitive_search(self):
        self.assertEqual(self.listed(format__exact="Офлайн", q="ХАКАТОН"), ["01", "03"])

    def test_date_navigation_uses_moscow_month(self):
        # 04 starts at 01:30 MSK on 1 January, which is still 31 December in UTC.
        self.assertEqual(self.listed(starts_at__year="2026", starts_at__month="12"), ["01", "02"])
        self.assertEqual(self.listed(starts_at__year="2027", starts_at__month="1"), ["04", "03"])


class CategoryAdminTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        import_text(csv_text(event_row("03", direction="Технологии и туризм"),
                             event_row("09", title="Спорт будущего", direction="Спорт и технологии")))
        self.sign_in()

    def test_events_can_be_filtered_by_category(self):
        tech = Category.objects.get(slug="tech")
        response = self.client.get(LIST_URL, {"category__id__exact": tech.pk})
        self.assertEqual([(event.pk, event.category.name) for event in response.context["cl"].result_list],
                         [("03", "Технологии")])
        self.assertContains(response, '<td class="field-category nowrap">Технологии</td>', html=True)

    def test_form_can_set_and_clear_category(self):
        tech = Category.objects.get(slug="tech")
        response = self.client.post(f"{LIST_URL}add/", form_data(source_id="manual", category=tech.pk))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Event.objects.get(pk="manual").category, tech)
        data = form_data(category="")
        data.pop("source_id")
        self.assertEqual(self.client.post(change_url("manual"), data).status_code, 302)
        self.assertIsNone(Event.objects.get(pk="manual").category)

    def test_used_category_has_event_count_and_cannot_be_deleted(self):
        sport = Category.objects.get(slug="sport")
        listing = self.client.get("/admin/events/category/")
        self.assertEqual(next(row for row in listing.context["cl"].result_list if row == sport).event_count, 1)
        response = self.client.post(f"/admin/events/category/{sport.pk}/delete/", {"post": "yes"})
        self.assertContains(response, "Спорт будущего")
        self.assertTrue(response.context["protected"])
        self.assertEqual(Event.objects.get(pk="09").category, sport)


class EventActionTests(AdminTestCase):
    def setUp(self):
        super().setUp()
        import_text(csv_text(
            event_row("01"), event_row("03"),
            event_row("09", title="Спорт будущего: встреча резидентов", direction="Спорт и технологии",
                      event_status="Завершено", registration_status="Закрыта", registration_deadline=""),
        ))
        self.sign_in()

    def run_action(self, action, *ids):
        return self.client.post(LIST_URL, {"action": action, "_selected_action": ids}, follow=True)

    def test_list_offers_actions_for_staff_permissions(self):
        updates = {"mark_moved", "mark_finished", "cancel", "close_registration"}
        cases = (
            ((), set()),
            (("change_event",), updates),
            (("add_event",), {"copy"}),
            (("change_event", "add_event"), updates | {"copy"}),
        )
        for index, (permissions, expected) in enumerate(cases):
            with self.subTest(permissions=permissions):
                staff = get_user_model().objects.create_user(f"staff-{index}", is_staff=True)
                staff.user_permissions.set(Permission.objects.filter(
                    content_type__app_label="events", codename__in=("view_event", *permissions),
                ))
                self.client.force_login(staff)
                page = self.client.get(LIST_URL)
                self.assertEqual(page.status_code, 200)
                form = page.context["action_form"]
                choices = {key for key, _ in form.fields["action"].choices if key} if form else set()
                self.assertEqual(choices, expected)

    def test_cancel_several_events(self):
        response = self.run_action("cancel", "01", "03")
        self.assertContains(response, "Отменено мероприятий: 2")
        self.assertEqual(set(Event.objects.filter(event_status="Отменено").values_list("pk", flat=True)), {"01", "03"})
        self.assertEqual(self.client.get("/api/events/").json(), [])

    def test_status_and_registration_actions(self):
        self.assertContains(self.run_action("mark_moved", "01"), "Перенесено мероприятий: 1")
        self.assertContains(self.run_action("mark_finished", "03"), "Завершено мероприятий: 1")
        self.assertContains(self.run_action("close_registration", "01", "03"), "Регистрация закрыта у мероприятий: 2")
        self.assertEqual(Event.objects.get(pk="01").event_status, "Перенесено")
        self.assertEqual(Event.objects.get(pk="03").event_status, "Завершено")
        self.assertEqual(set(Event.objects.filter(pk__in=["01", "03"]).values_list("registration_status", flat=True)), {"Закрыта"})

    def test_copy_keeps_original(self):
        original = Event.objects.values().get(pk="09")
        self.assertContains(self.run_action("copy", "09"), "Скопировано мероприятий: 1")
        self.assertEqual(Event.objects.values().get(pk="09"), original)
        copy = Event.objects.exclude(pk__in=["01", "03", "09"]).get()
        self.assertRegex(copy.source_id, r"^admin-[0-9a-f]{8}$")
        self.assertEqual(copy.title, "Спорт будущего: встреча резидентов (копия)")
        self.assertEqual(copy.event_status, "Запланировано")
        for field in ("direction", "short_description", "description", "description_long", "images", "promo_image"):
            self.assertEqual(getattr(copy, field), original[field])
