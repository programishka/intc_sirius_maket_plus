from datetime import datetime

from django.test import TestCase

from .test_import import csv_text, event_row, import_text


class EventFeedTests(TestCase):
    url = "/api/events/"

    def test_empty_and_invalid_limits(self):
        self.assertEqual(self.client.get(self.url).json(), [])
        for value in ("0", "11", "-2", "1.5", "abc", ""):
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
            "id title direction event_type starts_at ends_at format city venue event_status "
            "registration_status audience access price_type registration_deadline registration_url is_demo "
            "short_description images promo_image".split()
        ))
        self.assertIsNone(card["registration_deadline"])
        non_strings = {"registration_deadline", "is_demo", "images"}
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
