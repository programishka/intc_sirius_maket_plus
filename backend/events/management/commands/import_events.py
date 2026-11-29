import csv
import json
import sys
from collections import Counter
from contextlib import nullcontext
from datetime import datetime
from itertools import chain
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from events.categories import match_category
from events.models import Category, Event


COLUMNS = (
    "id title direction event_type start_at_msk end_at_msk format city venue_demo "
    "audience access price_type event_status registration_status registration_deadline "
    "short_description description program_demo source_url registration_url is_demo"
).split()
FIELD_NAMES = {
    "id": "source_id",
    "start_at_msk": "starts_at",
    "end_at_msk": "ends_at",
    "venue_demo": "venue",
}
MOSCOW = ZoneInfo("Europe/Moscow")
FULL_TEXT_COLUMNS = {"description", "short_description", "program_demo"}
IMAGE_COLUMNS = {"images", "promo_image"}
OPTIONAL_TEXT_COLUMNS = {"description_long"}
OPTIONAL_COLUMNS = IMAGE_COLUMNS | OPTIONAL_TEXT_COLUMNS


def check_header(header):
    missing = set(COLUMNS) - set(header)
    repeated = [key for key, count in Counter(header).items() if count > 1]
    if missing or repeated:
        raise CommandError(f"Строка 1, проверьте заголовки: {', '.join(sorted(missing) + repeated)}.")


def parse_event(row, line, optional_columns):
    if None in row:
        raise CommandError(f"Строка {line}: лишние значения после последнего поля.")
    for key in [*COLUMNS, *sorted(optional_columns)]:
        if row[key] is None:
            raise CommandError(f"Строка {line}, поле {key}: значение отсутствует.")
        if "\x00" in row[key]:
            raise CommandError(f"Строка {line}, поле {key}: недопустимый нулевой символ.")
        if key in FULL_TEXT_COLUMNS and not row[key].strip():
            raise CommandError(f"Строка {line}, поле {key}: текст обязателен.")
    values = {
        FIELD_NAMES.get(key, key): row[key] if key in FULL_TEXT_COLUMNS else row[key].strip()
        for key in COLUMNS
    }
    for key in ("start_at_msk", "end_at_msk"):
        try:
            values[FIELD_NAMES[key]] = datetime.strptime(row[key].strip(), "%Y-%m-%d %H:%M").replace(tzinfo=MOSCOW)
        except ValueError as exc:
            raise CommandError(f"Строка {line}, поле {key}: ожидается ГГГГ-ММ-ДД ЧЧ:ММ.") from exc
    flag = values["is_demo"].lower()
    if flag not in ("true", "false"):
        raise CommandError(f"Строка {line}, поле is_demo: ожидается true или false.")
    values["is_demo"] = flag == "true"
    values["registration_deadline"] = values["registration_deadline"] or None
    if "images" in optional_columns:
        try:
            values["images"] = json.loads(row["images"]) if row["images"].strip() else []
        except ValueError as exc:
            raise CommandError(f"Строка {line}, поле images: ожидается JSON-массив адресов.") from exc
        if not isinstance(values["images"], list):
            raise CommandError(f"Строка {line}, поле images: ожидается JSON-массив адресов.")
    if "promo_image" in optional_columns:
        values["promo_image"] = row["promo_image"].strip()
    if "description_long" in optional_columns:
        values["description_long"] = row["description_long"]
    event = Event(**values)
    try:
        event.full_clean(validate_unique=False, validate_constraints=False)
    except ValidationError as exc:
        source_names = {field: column for column, field in FIELD_NAMES.items()}
        details = ", ".join(
            f"{source_names.get(field, field)}: {', '.join(errors)}"
            for field, errors in exc.message_dict.items()
        )
        raise CommandError(f"Строка {line}, {details}") from exc
    return event


def read_events(stream):
    first_line = stream.readline().removeprefix("\ufeff")
    reader = csv.DictReader(chain((first_line,), stream), strict=True)
    try:
        check_header(reader.fieldnames or [])
        optional_columns = OPTIONAL_COLUMNS.intersection(reader.fieldnames or [])
        events = {}
        for row in reader:
            event = parse_event(row, reader.line_num, optional_columns)
            if event.pk in events:
                raise CommandError(f"Строка {reader.line_num}, поле id: повтор {event.pk}.")
            events[event.pk] = event
        return events, optional_columns
    except csv.Error as exc:
        raise CommandError(f"Ошибка CSV около строки {reader.line_num + 1}: {exc}") from exc


@transaction.atomic
def save_events(events, optional_columns):
    created = updated = 0
    categories = list(Category.objects.all())
    fields = [
        field.name for field in Event._meta.fields
        if not field.primary_key and field.name != "category"
        and (field.name not in OPTIONAL_COLUMNS or field.name in optional_columns)
    ]
    for source_id in sorted(events):
        event = events[source_id]
        values = {name: getattr(event, name) for name in fields}
        stored, is_new = Event.objects.select_for_update().get_or_create(
            pk=source_id,
            defaults={**values, "category": lambda: match_category(event.direction, categories)},
        )
        if is_new:
            created += 1
        else:
            changed = {key: value for key, value in values.items() if getattr(stored, key) != value}
            if "direction" in changed:
                changed["category"] = match_category(event.direction, categories)
            if changed:
                Event.objects.filter(pk=source_id).update(**changed)
                updated += 1
    return created, updated


class Command(BaseCommand):
    help = (
        "Импорт мероприятий из CSV (UTF-8). Необязательные колонки: images (JSON-массив), promo_image, "
        "description_long (Markdown). Без необязательной колонки сохранённое значение не меняется."
    )

    def add_arguments(self, parser):
        parser.add_argument("path", help="Путь к файлу или - для стандартного ввода.")

    def handle(self, *args, path, **options):
        try:
            source = nullcontext(sys.stdin) if path == "-" else open(path, encoding="utf-8-sig", newline="")
            with source as stream:
                events, optional_columns = read_events(stream)
        except (OSError, UnicodeError) as exc:
            raise CommandError(f"Не удалось прочитать CSV: {exc}") from exc
        created, updated = save_events(events, optional_columns)
        self.stdout.write(f"Обработано: {len(events)}, создано: {created}, обновлено: {updated}.")
