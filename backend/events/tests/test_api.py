from datetime import datetime

from django.test import TestCase

from events.categories import match_category
from events.models import Category

from .test_import import csv_text, event_row, import_text


class EventFeedTests(TestCase):
    url = "/api/events/"

    def test_empty_and_invalid_limits(self):
        self.assertEqual(self.client.get(self.url).json(), [])
        for value in ("0", "51", "-2", "1.5", "abc", ""):
            with self.subTest(value=value):
                response = self.client.get(self.url, {"limit": value})
                self.assertEqual(response.status_code, 400)
                self.assertIn("limit", response.json())

    def test_order_status_filter_limit_and_contract(self):
        rows = [event_row(f"{n:02}") for n in range(12, 0, -1)]
        rows[-1].update(registration_url="https://example.org/register", is_demo="false")
        rows += [event_row("13", event_status="Отменено"), event_row("00", event_status="Завершено")]
        rows[0].update(start_at_msk="2026-12-02 17:00", event_status="Перенесено", registration_status="Закрыта", registration_deadline="")
        import_text(csv_text(*rows))
        cards = self.client.get(self.url).json()
        self.assertEqual([card["id"] for card in cards], ["12"] + [f"{n:02}" for n in range(1, 10)])
        self.assertEqual(self.client.get(self.url, {"limit": 1}).json(), cards[:1])
        card = cards[0]
        self.assertEqual(set(card), set(
            "id title direction category category_color event_type starts_at ends_at format city venue event_status "
            "registration_status audience access price_type registration_deadline registration_url is_demo "
            "short_description images promo_image".split()
        ))
        self.assertIsNone(card["registration_deadline"])
        non_strings = {"registration_deadline", "is_demo", "images"}
        self.assertEqual(card["category"], "science")
        self.assertEqual(card["category_color"], "science")
        self.assertTrue(all(isinstance(value, str) for key, value in card.items() if key not in non_strings))
        self.assertEqual(card["images"], [])
        self.assertEqual(card["promo_image"], "")
        self.assertIs(card["is_demo"], True)
        self.assertIs(cards[1]["is_demo"], False)
        self.assertEqual(card["registration_url"], "")
        self.assertEqual(cards[1]["registration_url"], "https://example.org/register")
        self.assertEqual(cards[1]["registration_deadline"], "2026-12-01")
        for key in ("audience", "access", "price_type"):
            self.assertEqual(card[key], rows[0][key])
        self.assertEqual(card["event_status"], "Перенесено")
        self.assertEqual(card["registration_status"], "Закрыта")
        self.assertEqual(datetime.fromisoformat(card["starts_at"]), datetime.fromisoformat("2026-12-02T14:00:00Z"))
        self.assertIsNotNone(datetime.fromisoformat(card["ends_at"]).utcoffset())


class EventDetailsTests(TestCase):
    def test_any_status_full_fields_and_unknown_id(self):
        description = "Вводный абзац.\n\n### Темы обсуждения\n\n- Форматы\n- Безопасность\n"
        long_description = "Первый абзац новости.\n\n**«Проект»** — разработка.\n"
        import_text(csv_text(
            event_row("09", event_status="Завершено", registration_status="Закрыта", description=description,
                      description_long=long_description),
            event_row("12", event_status="Отменено", description_long=""),
            event_row("04", description_long=""),
            extra_columns=("description_long",),
        ))
        feed = self.client.get("/api/events/").json()

        finished = self.client.get("/api/events/09/")
        self.assertEqual(finished.status_code, 200)
        event = finished.json()
        self.assertEqual(set(event), set(feed[0]) | {"description", "description_long", "program_demo", "source_url"})
        self.assertEqual(event["id"], "09")
        self.assertEqual(event["event_status"], "Завершено")
        self.assertEqual(event["description"], description)
        self.assertEqual(event["description_long"], long_description)
        self.assertNotIn("description_long", feed[0])
        self.assertEqual(event["program_demo"], "Лекция\nВопросы")
        self.assertEqual(event["source_url"], "https://example.org/news/1")
        self.assertIsNotNone(datetime.fromisoformat(event["starts_at"]).utcoffset())

        cancelled = self.client.get("/api/events/12/")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["event_status"], "Отменено")
        self.assertEqual(cancelled.json()["description_long"], "")

        self.assertEqual(self.client.get("/api/events/999/").status_code, 404)
        self.assertEqual(self.client.get("/api/events/").json(), feed)
        self.assertEqual([card["id"] for card in feed], ["04"])


class EventCategoryTests(TestCase):
    def test_demo_directions_synonyms_and_unknown(self):
        expected = {
            "Технологии и бизнес": "tech",
            "Образование и ИИ": "education",
            "Технологии и туризм": "tech",
            "Бизнес и кооперация": "business",
            "Наука и просвещение": "science",
            "Технологии и наука": "tech",
            "Предпринимательство": "business",
            "ИТ и образование": "tech",
            "Спорт и технологии": "sport",
            "Биомедицина и фармацевтика": "science",
            "Наука и инновации": "science",
            "  СПОРТ будущего": "sport",
            "ит-решения": "tech",
            "Культура и искусство": None,
            "": None,
        }
        categories = list(Category.objects.all())
        for direction, category in expected.items():
            with self.subTest(direction=direction):
                match = match_category(direction, categories)
                self.assertEqual(match.slug if match else None, category)

    def test_category_in_feed_and_details(self):
        import_text(csv_text(event_row("10", direction="Биомедицина и фармацевтика"),
                             event_row("20", direction="Культура и искусство")))
        feed = {card["id"]: (card["category"], card["category_color"])
                for card in self.client.get("/api/events/").json()}
        self.assertEqual(feed, {"10": ("science", "science"), "20": ("neutral", "neutral")})
        event = self.client.get("/api/events/10/").json()
        self.assertEqual((event["category"], event["category_color"]), ("science", "science"))


class CategoryDirectoryTests(TestCase):
    url = "/api/event-categories/"

    def test_seeded_order_and_contract(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"slug": slug, "name": name, "color": slug} for slug, name in (
                ("science", "Наука"), ("tech", "Технологии"), ("business", "Бизнес"),
                ("education", "Образование"), ("sport", "Спорт"),
            )
        ])

    def test_invalid_slug_is_rejected_before_querying_the_catalog(self):
        for slug in ("culture art", "а" * 5, "x" * 51):
            with self.subTest(slug=slug), self.assertNumQueries(0):
                response = self.client.get("/api/events/", {"category": slug})
                self.assertEqual(response.status_code, 400)
                self.assertIn("category", response.json())

    def test_directory_order_and_filter_use_slug_not_color_or_direction(self):
        Category.objects.filter(slug="sport").update(order=0)
        Category.objects.create(name="Культура", slug="culture", color="neutral", order=5,
                                keywords="культура, искусство")
        Category.objects.create(name="Аналитика", slug="analytics", color="tech", order=5)
        import_text(csv_text(event_row("01", direction="Искусство и дизайн"),
                             event_row("02", direction="История города")))

        self.assertEqual([category["slug"] for category in self.client.get(self.url).json()],
                         ["sport", "science", "tech", "business", "education", "analytics", "culture"])
        response = self.client.get("/api/events/", {"category": "culture"})
        self.assertEqual(response.status_code, 200)
        cards = response.json()
        self.assertEqual([(card["id"], card["category"], card["category_color"]) for card in cards],
                         [("01", "culture", "neutral")])
        response = self.client.get("/api/events/", {"category": "neutral"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([card["id"] for card in response.json()], ["02"])

        response = self.client.get("/api/events/", {"category": "unknown"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("category", response.json())


# Поля демонабора, которые участвуют в фильтрах: ID, направление, тип, начало, окончание,
# формат, доступ, стоимость, статус события, статус регистрации, название, краткое описание.
DEMO = (
    ("01", "Технологии и бизнес", "Форум", "2026-12-10 10:00", "2026-12-11 18:00", "Офлайн", "Для всех", "Бесплатно", "Запланировано", "Открыта", "Сириус Инновации", "Форум о выводе технологий на рынок."),
    ("02", "Образование и ИИ", "Хакатон", "2026-12-05 10:00", "2026-12-06 17:00", "Офлайн", "По отбору", "Бесплатно", "Запланировано", "Закрыта", "Хакатон Старт", "Командная работа школьников."),
    ("03", "Технологии и туризм", "Форум", "2026-12-15 10:30", "2026-12-15 17:00", "Гибрид", "Для всех", "Платно", "Запланировано", "Открыта", "Технологии будущего", "Решения для туризма."),
    ("04", "Бизнес и кооперация", "Деловая встреча", "2026-12-03 16:00", "2026-12-03 19:00", "Офлайн", "Только резиденты", "Бесплатно", "Запланировано", "Открыта", "Встреча резидентов: новые проекты", "Знакомство с резидентами."),
    ("05", "Наука и просвещение", "Лекторий", "2026-12-23 12:00", "2026-12-23 15:00", "Офлайн", "Для всех", "Бесплатно", "Запланировано", "Скоро", "Открытый лекторий", "Выступления о науке."),
    ("06", "Технологии и наука", "Выставка", "2026-12-23 11:00", "2026-12-23 18:00", "Офлайн", "Для всех", "Бесплатно", "Запланировано", "Открыта", "Выставка проектов", "Технологические проекты."),
    ("07", "Предпринимательство", "Интенсив", "2026-12-08 09:30", "2026-12-09 17:00", "Гибрид", "По отбору", "Бесплатно", "Запланировано", "Закрыта", "Акселератор Сириус", "Интенсив для команд."),
    ("08", "ИТ и образование", "Хакатон", "2026-12-18 10:00", "2026-12-20 18:00", "Офлайн", "По отбору", "Бесплатно", "Перенесено", "Закрыта", "Ctrl+Vibe: мобильная разработка", "Практический хакатон по созданию продуктов."),
    ("09", "Спорт и технологии", "Деловая встреча", "2026-11-20 15:00", "2026-11-20 18:00", "Офлайн", "По приглашению", "Бесплатно", "Завершено", "Закрыта", "Спорт будущего: встреча резидентов", "Обсуждение решений."),
    ("10", "Биомедицина и фармацевтика", "Международный форум", "2027-01-22 09:00", "2027-01-22 17:00", "Гибрид", "Для всех", "Платно", "Запланировано", "Скоро", "Фармацевтический форум", "Международное сотрудничество."),
    ("11", "Наука и инновации", "Конференция", "2026-12-17 11:00", "2026-12-17 15:00", "Онлайн", "Для всех", "Бесплатно", "Запланировано", "Открыта", "Конференция центров", "Обмен практиками."),
    ("12", "Бизнес и кооперация", "Нетворкинг", "2026-12-12 15:00", "2026-12-12 18:00", "Офлайн", "По приглашению", "Бесплатно", "Отменено", "Закрыта", "Встреча резидентов: нетворкинг", "Неформальная встреча компаний."),
)
DEMO_FIELDS = ("direction", "event_type", "start_at_msk", "end_at_msk", "format", "access", "price_type",
               "event_status", "registration_status", "title", "short_description")


def import_demo():
    import_text(csv_text(*(event_row(source_id, **dict(zip(DEMO_FIELDS, values, strict=True)))
                           for source_id, *values in DEMO)))


class EventFilterTests(TestCase):
    url = "/api/events/"

    def setUp(self):
        import_demo()

    def ids(self, params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200, response.content)
        return [card["id"] for card in response.json()]

    def test_default_and_extended_limit(self):
        expected = ["04", "02", "07", "01", "03", "11", "08", "06", "05", "10"]
        self.assertEqual(self.ids({"limit": 10}), expected)
        self.assertEqual(self.ids({"limit": 50}), expected)

    def test_formats_or_within_group(self):
        self.assertEqual(self.ids({"format": ["Онлайн", "Гибрид"]}), ["07", "03", "11", "10"])

    def test_statuses_on_request(self):
        self.assertEqual(self.ids({"status": ["Завершено", "Отменено"]}), ["09", "12"])
        self.assertNotIn("08", self.ids({"status": "Запланировано"}))

    def test_text_search_ignores_case_and_edges(self):
        self.assertEqual(self.ids({"q": " ХАКАТОН "}), ["02", "08"])
        self.assertEqual(self.ids({"q": ""}), self.ids({}))

    def test_text_participation_values(self):
        self.assertEqual(self.ids({"price": "Платно", "access": "Для всех"}), ["03", "10"])
        self.assertEqual(self.ids({"access": "Нет такого"}), [])
        self.assertEqual(self.ids({"type": ["Хакатон", "Лекторий"], "registration": "Закрыта"}), ["02", "08"])

    def test_category_and_format(self):
        self.assertEqual(self.ids({"category": "tech", "format": "Гибрид"}), ["03"])
        self.assertEqual(self.ids({"category": "science"}), ["11", "05", "10"])
        self.assertEqual(self.ids({"category": "sport"}), [])
        self.assertEqual(self.ids({"category": "sport", "status": "Завершено"}), ["09"])

    def test_limit_applies_after_category(self):
        self.assertEqual(self.ids({"category": "science", "limit": 1}), ["11"])

    def test_moscow_period_overlaps(self):
        self.assertEqual(self.ids({"from": "2026-12-09", "to": "2026-12-09"}), ["07"])
        self.assertEqual(self.ids({"from": "2026-12-23", "to": "2026-12-23"}), ["06", "05"])
        self.assertEqual(self.ids({"from": "2026-12-20"}), ["08", "06", "05", "10"])
        self.assertEqual(self.ids({"to": "2026-12-05"}), ["04", "02"])

    def test_period_accepts_first_and_last_iso_dates(self):
        self.assertEqual(self.ids({"from": "0001-01-01", "to": "9999-12-31"}), self.ids({}))

    def test_invalid_parameters(self):
        for params in ({"category": "culture"}, {"from": "2026-13-01"}, {"to": "20261201"},
                       {"from": "2026-12-10", "to": "2026-12-09"}, {"format": "Оффлайн"}, {"registration": "Да"}, {"status": "Архив"}, {"q": "я" * 101}):
            with self.subTest(params=params):
                response = self.client.get(self.url, params)
                self.assertEqual(response.status_code, 400)
                self.assertIn(next(iter(params)), response.json())


class EventFilterOptionsTests(TestCase):
    url = "/api/event-filters/"
    fixed = {
        "format": ["Офлайн", "Онлайн", "Гибрид"],
        "registration": ["Открыта", "Скоро", "Закрыта"],
        "status": ["Запланировано", "Перенесено", "Завершено", "Отменено"],
    }

    def test_demo_values(self):
        import_demo()
        options = self.client.get(self.url).json()
        self.assertEqual(options, self.fixed | {
            "price": ["Бесплатно", "Платно"],
            "access": ["Для всех", "По отбору", "По приглашению", "Только резиденты"],
            "type": sorted({row[2] for row in DEMO}),
        })
        self.assertEqual(len(options["type"]), 9)
        self.assertEqual(self.client.get("/api/events/04/").status_code, 200)

    def test_empty_catalog(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.fixed | {"access": [], "price": [], "type": []})
