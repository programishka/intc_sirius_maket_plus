import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db.models import Q

from .models import Category, Event


MAX_QUERY_LENGTH = 100
DEFAULT_STATUSES = (Event.Status.PLANNED, Event.Status.MOVED)
MOSCOW = ZoneInfo("Europe/Moscow")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class InvalidParameter(Exception):
    def __init__(self, name, message):
        super().__init__(message)
        self.name = name
        self.message = message


@dataclass(frozen=True)
class EventFilter:
    category: str = ""
    formats: tuple = ()
    access: tuple = ()
    prices: tuple = ()
    registrations: tuple = ()
    types: tuple = ()
    statuses: tuple = ()
    query: str = ""
    period_from: date | None = None
    period_to: date | None = None


def parse_limit(params, maximum=50, default="10"):
    raw = params.get("limit", default)
    if raw not in {str(number) for number in range(1, maximum + 1)}:
        raise InvalidParameter("limit", f"Укажите целое число от 1 до {maximum}.")
    return int(raw)


def parse_event_filter(params):
    """Читает условия подборки из параметров запроса; недопустимое значение — ошибка параметра."""
    period_from, period_to = _period(params)
    return EventFilter(
        category=_category(params),
        formats=_choices(params, "format", Event.Format),
        access=_values(params, "access"),
        prices=_values(params, "price"),
        registrations=_choices(params, "registration", Event.Registration),
        types=_values(params, "type"),
        statuses=_choices(params, "status", Event.Status),
        query=_query(params),
        period_from=period_from,
        period_to=period_to,
    )


def filtered_events(event_filter):
    """События, подходящие под условия, в порядке начала и ID источника."""
    conditions = {
        "event_status__in": event_filter.statuses or DEFAULT_STATUSES,
        "format__in": event_filter.formats,
        "access__in": event_filter.access,
        "price_type__in": event_filter.prices,
        "registration_status__in": event_filter.registrations,
        "event_type__in": event_filter.types,
    }
    events = Event.objects.filter(**{lookup: values for lookup, values in conditions.items() if values})
    if event_filter.category == Category.Color.NEUTRAL:
        events = events.filter(category__isnull=True)
    elif event_filter.category:
        events = events.filter(category__slug=event_filter.category)
    if event_filter.query:
        events = events.filter(Q(title__icontains=event_filter.query) | Q(short_description__icontains=event_filter.query))
    if event_filter.period_from:
        events = events.filter(ends_at__gte=_moscow_day_start(event_filter.period_from))
    if event_filter.period_to:
        last_day = event_filter.period_to
        if last_day == date.max:
            events = events.filter(starts_at__lte=datetime.combine(last_day, time.max, tzinfo=MOSCOW))
        else:
            events = events.filter(starts_at__lt=_moscow_day_start(last_day + timedelta(days=1)))
    return events.order_by("starts_at", "source_id")


def filter_options():
    """Значения для меню фильтров: фиксированные списки модели и встречающиеся в каталоге условия."""
    return {
        "format": list(Event.Format.values),
        "access": _catalog_values("access"),
        "price": _catalog_values("price_type"),
        "registration": [Event.Registration.OPEN, Event.Registration.SOON, Event.Registration.CLOSED],
        "type": _catalog_values("event_type"),
        "status": list(Event.Status.values),
    }


def _catalog_values(field):
    return sorted(Event.objects.values_list(field, flat=True).distinct())


def _category(params):
    category = params.get("category", "")
    if not category or category == Category.Color.NEUTRAL:
        return category
    try:
        Category._meta.get_field("slug").run_validators(category)
    except ValidationError:
        raise InvalidParameter("category", "Недопустимый код категории.") from None
    if not Category.objects.filter(slug=category).exists():
        raise InvalidParameter("category", "Неизвестный код категории.")
    return category


def _period(params):
    period_from, period_to = _date(params, "from"), _date(params, "to")
    if period_from and period_to and period_from > period_to:
        raise InvalidParameter("from", "Начало периода позже окончания.")
    return period_from, period_to


def _date(params, name):
    raw = params.get(name, "")
    if not raw:
        return None
    try:
        if not ISO_DATE.fullmatch(raw):
            raise ValueError
        return date.fromisoformat(raw)
    except ValueError:
        raise InvalidParameter(name, "Укажите дату в формате ГГГГ-ММ-ДД.") from None


def _moscow_day_start(day):
    return datetime.combine(day, time.min, tzinfo=MOSCOW)


def _values(params, name):
    return tuple(value for value in params.getlist(name) if value)


def _choices(params, name, choices):
    values = _values(params, name)
    if any(value not in choices.values for value in values):
        raise InvalidParameter(name, f"Допустимые значения: {', '.join(choices.values)}.")
    return values


def _query(params):
    query = params.get("q", "").strip()
    if len(query) > MAX_QUERY_LENGTH:
        raise InvalidParameter("q", f"Не длиннее {MAX_QUERY_LENGTH} символов.")
    return query
