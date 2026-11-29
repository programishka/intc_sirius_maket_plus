from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError, connections, transaction
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature

from events.models import EventRegistration
from .test_import import csv_text, event_row, import_text


class RegistrationModelTests(TestCase):
    def test_guest_account_uniqueness_and_reimport(self):
        import_text(csv_text(event_row()))
        values = dict(event_id="01", first_name="Анна", last_name="О’Нил", phone="1234567", category="Студент")
        guest = EventRegistration.objects.create(email="guest@example.org", **values)
        user = get_user_model().objects.create_user("visitor")
        member = EventRegistration.objects.create(user=user, email="member@example.org", **values)
        with self.assertRaises(IntegrityError), transaction.atomic():
            EventRegistration.objects.create(email="GUEST@example.org", **values)
        import_text(csv_text(event_row(title="Новое название")))
        guest.refresh_from_db()
        self.assertEqual(guest.event.title, "Новое название")
        self.assertIsNone(guest.user)
        self.assertIsNotNone(guest.created_at)
        self.assertEqual(member.user, user)


class RegistrationValidationTests(TestCase):
    valid = {"firstName": "Анна-Мария", "lastName": "О’Нил", "email": "Anna+forum@example.org",
             "phone": "+7 (900) 123-45-67", "category": "Представитель компании"}

    def test_field_contract(self):
        from events.registrations import RegistrationForm

        self.assertEqual(set(RegistrationForm({}).errors), set(self.valid))
        for field in self.valid:
            for value in (None, 12, False, [], {}, "", "   ", "\ud800"):
                with self.subTest(field=field, value=value):
                    self.assertIn(field, RegistrationForm(self.valid | {field: value}).errors)
        for field in ("firstName", "lastName", "category"):
            for size in (1, 100, 101):
                self.assertEqual(RegistrationForm(self.valid | {field: "я" * size}).is_valid(), size <= 100)
        for phone, ok in [("123456", False), ("1234567", True), ("1"*15, True), ("1"*16, False),
                          ("123+4567", False), ("123456a", False)]:
            self.assertEqual(RegistrationForm(self.valid | {"phone": phone}).is_valid(), ok)
        for email, ok in [("no-at", False), ("a..b@test.org", False), ("a@-bad.org", False),
                          ("a"*248+"@x.org", True), ("a"*249+"@x.org", False)]:
            self.assertEqual(RegistrationForm(self.valid | {"email": email}).is_valid(), ok)
        form = RegistrationForm({key: "\ufeff" + value + "\xa0" for key, value in self.valid.items()})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data, self.valid | {"email": self.valid["email"].lower()})


class RegistrationAPITests(TestCase):
    url = "/api/events/01/registrations/"

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        import_text(csv_text(event_row()))
        self.data = RegistrationValidationTests.valid
        self.headers = {"X-CSRFToken": self.client.get("/api/auth/me/").json()["csrfToken"]}

    def post(self, data, url=None):
        return self.client.post(url or self.url, data, content_type="application/json", headers=self.headers)

    def test_session_and_identity(self):
        self.assertEqual(self.client.post(self.url, self.data, content_type="application/json").status_code, 403)
        self.assertEqual(self.post(self.data | {"user": 13}).status_code, 201)
        self.assertIsNone(EventRegistration.objects.get().user_id)
        user = get_user_model().objects.create_user("member")
        self.client.force_login(user)
        self.assertEqual(self.post(self.data | {"email": "user@example.org", "user": 13}).status_code, 201)
        self.assertEqual(EventRegistration.objects.get(email="user@example.org").user, user)

    def test_json_decoder_limit_is_a_client_error(self):
        with patch("events.registrations.json.loads", side_effect=RecursionError):
            response = self.post(self.data)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(EventRegistration.objects.exists())

    def test_errors_and_eligibility(self):
        from events.models import Event

        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.post({}, self.url).json()["errors"].keys(), self.data.keys())
        self.assertEqual(self.post("not JSON").status_code, 400)
        self.assertEqual(self.client.post(self.url, "x", content_type="text/plain", headers=self.headers).status_code, 415)
        self.assertEqual(self.post(self.data, "/api/events/missing/registrations/").status_code, 404)
        for overrides in ({"event_status": "Завершено"}, {"event_status": "Отменено"},
                          {"registration_status": "Скоро"}, {"registration_status": "Закрыта"},
                          {"registration_url": "https://example.org/register"}):
            import_text(csv_text(event_row(**overrides)))
            self.assertEqual(self.post(self.data).status_code, 409)
        self.assertTrue(Event.objects.exists())
        self.assertFalse(EventRegistration.objects.exists())


class ConcurrentRegistrationTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_simultaneous_requests_and_retry(self):
        import_text(csv_text(event_row(), event_row("02")))
        barrier = Barrier(2)
        data = RegistrationValidationTests.valid
        url = "/api/events/01/registrations/"

        def submit(email):
            try:
                barrier.wait(timeout=10)
                return Client().post(url, data | {"email": email}, content_type="application/json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(submit, [data["email"], data["email"].upper()]))
        self.assertEqual(sorted(statuses), [201, 409])
        retry = self.client.post(url, data, content_type="application/json")
        self.assertEqual(retry.json()["code"], "already_registered")
        self.assertEqual(EventRegistration.objects.count(), 1)
        other = self.client.post("/api/events/02/registrations/", data, content_type="application/json")
        self.assertEqual(other.status_code, 201)


class RegistrationAdminTests(TestCase):
    def test_permissions_sort_filter_and_details(self):
        from django.contrib.auth.models import Permission
        from django.utils import timezone

        import_text(csv_text(event_row(), event_row("02", event_type="Хакатон")))
        values = dict(first_name="Анна", last_name="О’Нил", phone="1234567", category="Студент")
        entries = [EventRegistration.objects.create(event_id=event_id, email=f"user{i}@example.org", **values)
                   for i, event_id in enumerate(("01", "02", "01"))]
        url = "/admin/events/eventregistration/"
        self.assertEqual(self.client.get(url).status_code, 302)
        staff = get_user_model().objects.create_user("viewer", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(codename="view_eventregistration"))
        filtered = {"event__event_type": "Форум"}
        def listed(params):
            response = self.client.get(url, params)
            self.assertEqual(response.status_code, 200)
            return list(response.context["cl"].result_list)
        self.assertEqual(listed(filtered), [entries[2], entries[0]])
        self.assertEqual(listed(filtered | {"o": "3"}), [entries[0], entries[2]])
        detail = self.client.get(f"{url}{entries[0].pk}/change/")
        for value in (*values.values(), entries[0].email):
            self.assertContains(detail, value)
        from zoneinfo import ZoneInfo
        moscow_time = timezone.localtime(entries[0].created_at, ZoneInfo("Europe/Moscow")).strftime("%H:%M")
        self.assertContains(detail, moscow_time)
