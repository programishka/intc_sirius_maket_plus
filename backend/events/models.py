from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models


image_url_error = "Укажите корректный адрес изображения."
absolute_image_url = URLValidator(schemes=["http", "https"], message=image_url_error, code="invalid_image_url")


def validate_image_url(value):
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise ValidationError(image_url_error)
    if value.startswith("/") and not value.startswith("//") and not any(char.isspace() or char == "\\" for char in value):
        return
    absolute_image_url(value)


def validate_images(values):
    if not isinstance(values, list):
        raise ValidationError("Укажите список адресов изображений.")
    for value in values:
        validate_image_url(value)


class Category(models.Model):
    class Color(models.TextChoices):
        SCIENCE = "science", "Наука"
        TECH = "tech", "Технологии"
        BUSINESS = "business", "Бизнес"
        EDUCATION = "education", "Образование"
        SPORT = "sport", "Спорт"
        NEUTRAL = "neutral", "Нейтральный"

    name = models.CharField("Название", max_length=60, unique=True)
    slug = models.SlugField("Код", unique=True)
    color = models.CharField("Цвет", max_length=9, choices=Color)
    order = models.PositiveSmallIntegerField("Порядок")
    keywords = models.CharField("Ключевые слова", blank=True, help_text="Через запятую.")

    class Meta:
        verbose_name = "категория"
        verbose_name_plural = "категории"
        ordering = ("order", "name")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(slug="neutral"),
                name="category_slug_not_neutral",
                violation_error_message="Код neutral зарезервирован для мероприятий без категории.",
            ),
        ]

    def __str__(self):
        return self.name


class Event(models.Model):
    class Status(models.TextChoices):
        PLANNED = "Запланировано", "Запланировано"
        MOVED = "Перенесено", "Перенесено"
        FINISHED = "Завершено", "Завершено"
        CANCELLED = "Отменено", "Отменено"

    class Format(models.TextChoices):
        OFFLINE = "Офлайн", "Офлайн"
        ONLINE = "Онлайн", "Онлайн"
        HYBRID = "Гибрид", "Гибрид"

    class Registration(models.TextChoices):
        OPEN = "Открыта", "Открыта"
        CLOSED = "Закрыта", "Закрыта"
        SOON = "Скоро", "Скоро"

    source_id = models.CharField("ID", primary_key=True, max_length=100)
    title = models.TextField("Название")
    direction = models.TextField("Направление")
    category = models.ForeignKey(Category, verbose_name="Категория", null=True, blank=True,
                                 on_delete=models.PROTECT, related_name="events")
    event_type = models.TextField("Тип события")
    starts_at = models.DateTimeField("Начало")
    ends_at = models.DateTimeField("Окончание")
    format = models.CharField("Формат", choices=Format)
    city = models.TextField("Город")
    venue = models.TextField("Площадка")
    audience = models.TextField("Аудитория")
    access = models.TextField("Доступ")
    price_type = models.TextField("Стоимость")
    event_status = models.CharField("Статус события", choices=Status)
    registration_status = models.CharField("Регистрация", choices=Registration)
    registration_deadline = models.DateField("Срок регистрации", null=True, blank=True)
    short_description = models.TextField("Краткое описание")
    description = models.TextField("Описание")
    description_long = models.TextField("Длинное описание (Markdown)", blank=True, default="")
    program_demo = models.TextField("Программа")
    source_url = models.URLField("Ссылка на источник", max_length=2048)
    registration_url = models.URLField("Ссылка на регистрацию", max_length=2048, blank=True)
    is_demo = models.BooleanField("Демо")
    images = models.JSONField("Галерея", default=list, blank=True, validators=[validate_images])
    promo_image = models.CharField("Обложка", max_length=2048, blank=True, validators=[validate_image_url])

    class Meta:
        verbose_name = "мероприятие"
        verbose_name_plural = "мероприятия"

    def __str__(self):
        return self.title


class EventRegistration(models.Model):
    event = models.ForeignKey(Event, verbose_name="Мероприятие", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="Аккаунт", null=True, blank=True,
                             on_delete=models.SET_NULL)
    first_name = models.CharField("Имя", max_length=100)
    last_name = models.CharField("Фамилия", max_length=100)
    email = models.EmailField("Электронная почта")
    phone = models.TextField("Телефон")
    category = models.CharField("Категория участника", max_length=100)
    created_at = models.DateTimeField("Дата подачи", auto_now_add=True)

    class Meta:
        verbose_name = "заявка"
        verbose_name_plural = "заявки"
        constraints = [
            models.UniqueConstraint(models.F("event"), models.functions.Lower("email"),
                                    name="event_registration_email_unique"),
        ]

    def __str__(self):
        return f"{self.last_name} {self.first_name}"
