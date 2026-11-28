from django.db import models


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
    program_demo = models.TextField()
    source_url = models.URLField(max_length=2048)
    registration_url = models.URLField(max_length=2048, blank=True)
    is_demo = models.BooleanField()
