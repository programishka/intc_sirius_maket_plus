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


class Event(models.Model):
    class Status(models.TextChoices):
        PLANNED = "Запланировано"
        MOVED = "Перенесено"
        FINISHED = "Завершено"
        CANCELLED = "Отменено"

    class Format(models.TextChoices):
        OFFLINE = "Офлайн"
        ONLINE = "Онлайн"
        HYBRID = "Гибрид"

    class Registration(models.TextChoices):
        OPEN = "Открыта"
        CLOSED = "Закрыта"
        SOON = "Скоро"

    source_id = models.CharField(primary_key=True, max_length=100)
    title = models.TextField()
    direction = models.TextField()
    event_type = models.TextField()
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    format = models.CharField(choices=Format)
    city = models.TextField()
    venue = models.TextField()
    audience = models.TextField()
    access = models.TextField()
    price_type = models.TextField()
    event_status = models.CharField(choices=Status)
    registration_status = models.CharField(choices=Registration)
    registration_deadline = models.DateField(null=True, blank=True)
    short_description = models.TextField()
    description = models.TextField()
    description_long = models.TextField(blank=True, default="")
    program_demo = models.TextField()
    source_url = models.URLField(max_length=2048)
    registration_url = models.URLField(max_length=2048, blank=True)
    is_demo = models.BooleanField()
    images = models.JSONField(default=list, blank=True, validators=[validate_images])
    promo_image = models.CharField(max_length=2048, blank=True, validators=[validate_image_url])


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
