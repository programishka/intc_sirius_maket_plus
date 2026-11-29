import csv
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from events.management.commands.import_events import COLUMNS
from events.models import Event


def event_row(source_id="01", **overrides):
    row = dict(zip(COLUMNS, (
        source_id, 'Форум «Сириус», день 1', "Наука", "Форум", "2026-12-03 16:00",
        "2026-12-03 19:00", "Офлайн", "Сириус", "Технопарк", "Резиденты",
        "Для всех", "Бесплатно", "Запланировано", "Открыта", "2026-12-01",
        "Кратко", "Подробно", "Лекция\nВопросы", "https://example.org/news/1", "", "true",
    ), strict=True))
    return row | overrides


def csv_text(*rows, quoting=csv.QUOTE_MINIMAL, extra_columns=()):
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=[*COLUMNS, *extra_columns], quoting=quoting)
    writer.writeheader()
    writer.writerows(rows)
    return "\ufeff" + out.getvalue()


def import_text(text):
    output = StringIO()
    with patch("sys.stdin", StringIO(text, newline="")):
        call_command("import_events", "-", stdout=output)
    return output.getvalue()


class ImportTests(TestCase):
    def test_path_and_stdin_round_trip(self):
        row = event_row(short_description=" Кратко ", description="  Доклад\n", program_demo="  Лекция\n  Вопросы\n")
        content = csv_text(row, quoting=csv.QUOTE_ALL)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "Файл событий.csv"
            path.write_bytes(content.encode("utf-8"))
            call_command("import_events", str(path), stdout=StringIO())
        original = Event.objects.values().get(pk="01")
        Event.objects.all().delete()
        import_text(content)
        self.assertEqual(Event.objects.values().get(), original)
        self.assertEqual(len(original), 24)
        self.assertEqual(original["description_long"], "")
        self.assertEqual(original["title"], row["title"])
        self.assertEqual(original["description"], row["description"])
        self.assertEqual(original["short_description"], row["short_description"])
        self.assertEqual(original["program_demo"], row["program_demo"])
        self.assertEqual(original["starts_at"].isoformat(), "2026-12-03T13:00:00+00:00")
        self.assertEqual(original["registration_deadline"], date(2026, 12, 1))
        self.assertEqual(original["registration_url"], "")
        self.assertIs(original["is_demo"], True)

    def test_repeat_and_partial_update(self):
        content = csv_text(event_row(), event_row("02", registration_deadline="", is_demo="false"))
        self.assertIn("Обработано: 2, создано: 2, обновлено: 0", import_text(content))
        self.assertIn("создано: 0, обновлено: 0", import_text(content))
        self.assertIn("создано: 0, обновлено: 1", import_text(csv_text(event_row(title="Новый форум"))))
        self.assertEqual(Event.objects.get(pk="01").title, "Новый форум")
        second = Event.objects.get(pk="02")
        self.assertIsNone(second.registration_deadline)
        self.assertIs(second.is_demo, False)

    def test_validation_before_any_write(self):
        first = event_row(program_demo="Доклад")
        import_text(csv_text(first))
        for overrides, column in (
            ({"start_at_msk": "вчера"}, "start_at_msk"),
            ({"id": "01"}, "id"),
            ({"registration_deadline": "завтра"}, "registration_deadline"),
            ({"source_url": "broken"}, "source_url"),
            ({"is_demo": "да"}, "is_demo"),
            ({"title": ""}, "title"),
            ({"description": "   "}, "description"),
        ):
            with self.subTest(column=column):
                invalid = event_row("02", program_demo="Лекция") | overrides
                with self.assertRaisesRegex(CommandError, f"Строка 3, .*{column}"):
                    import_text(csv_text(first | {"title": "Изменено"}, invalid))
                self.assertEqual(Event.objects.get().title, first["title"])
        with self.assertRaisesRegex(CommandError, "Строка 1, .*direction"):
            import_text(csv_text(first).replace("direction,", "other,", 1))

    def test_image_columns_can_be_set_cleared_or_omitted(self):
        images = ["/event-covers/01.webp", "https://example.org/second.jpg"]
        promo = "/event-covers/promo.webp"
        columns = ("images", "promo_image")
        row = event_row(images='["/event-covers/01.webp", "https://example.org/second.jpg"]', promo_image=promo)
        import_text(csv_text(row, extra_columns=columns))
        import_text(csv_text(event_row(title="Новый заголовок")))
        event = Event.objects.get()
        self.assertEqual(event.images, images)
        self.assertEqual(event.promo_image, promo)
        card = self.client.get("/api/events/").json()[0]
        self.assertEqual(card["images"], images)
        self.assertEqual(card["promo_image"], promo)

        with self.assertRaisesRegex(CommandError, "Строка 3, images: Укажите корректный адрес изображения"):
            import_text(csv_text(event_row(images='["//example.org/image.jpg"]'), extra_columns=("images",)))
        import_text(csv_text(event_row(images="[]"), extra_columns=("images",)))
        event.refresh_from_db()
        self.assertEqual(event.images, [])
        self.assertEqual(event.promo_image, promo)

    def test_long_description_can_be_set_kept_or_cleared(self):
        markdown = "Вводный абзац.\n\n**«Проект»** делает приборы.\n\n- пункт\n"
        import_text(csv_text(event_row(description_long=markdown), extra_columns=("description_long",)))
        self.assertEqual(Event.objects.get().description_long, markdown)

        self.assertIn("обновлено: 1", import_text(csv_text(event_row(title="Без длинного описания"))))
        self.assertEqual(Event.objects.get().description_long, markdown)

        import_text(csv_text(event_row(title="Без длинного описания", description_long=""), extra_columns=("description_long",)))
        event = Event.objects.get()
        self.assertEqual(event.description_long, "")
        self.assertEqual(event.title, "Без длинного описания")

        with self.assertRaisesRegex(CommandError, r"Строка \d+, поле description_long: недопустимый нулевой символ"):
            import_text(csv_text(event_row(description_long="текст\x00"), extra_columns=("description_long",)))
