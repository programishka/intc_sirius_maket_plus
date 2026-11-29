import secrets

from django import forms
from django.conf import settings
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.utils.html import format_html

from .models import Event, EventRegistration, validate_image_url


admin.site.site_header = "ИНТЦ «Сириус» · Администрирование"
admin.site.site_title = "ИНТЦ «Сириус»"
admin.site.index_title = "Управление сайтом"


def new_event_id():
    """A free ID for an event created in the admin; imported events keep their CSV IDs."""
    while True:
        source_id = f"admin-{secrets.token_hex(4)}"
        if not Event.objects.filter(pk=source_id).exists():
            return source_id


class ImageListField(forms.CharField):
    """The gallery as one address per line instead of a raw JSON list."""
    widget = forms.Textarea(attrs={"rows": 4, "cols": 80})

    def prepare_value(self, value):
        return "\n".join(value) if isinstance(value, list) else value

    def to_python(self, value):
        return [line.strip() for line in (value or "").splitlines() if line.strip()]

    def validate(self, value):
        for line, address in enumerate(value, start=1):
            try:
                validate_image_url(address)
            except ValidationError:
                raise ValidationError(f"Строка {line}: укажите корректный адрес изображения ({address}).")


class EventAdminForm(forms.ModelForm):
    images = ImageListField(
        label="Галерея", required=False,
        help_text="По одному адресу в строке: путь сайта (/event-covers/…) или http(s)-ссылка.",
    )

    class Meta:
        model = Event
        fields = "__all__"
        # These are TextFields in the database but hold one line each.
        widgets = {
            name: forms.TextInput(attrs={"class": "vTextField"})
            for name in ("title", "direction", "event_type", "city", "venue", "audience", "access", "price_type")
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "source_id" in self.fields:
            self.fields["source_id"].required = False
            self.fields["source_id"].help_text = "Оставьте пустым, чтобы ID создался автоматически."

    def clean(self):
        cleaned = super().clean()
        starts_at, ends_at = cleaned.get("starts_at"), cleaned.get("ends_at")
        if starts_at and ends_at and ends_at < starts_at:
            self.add_error("ends_at", "Окончание не может быть раньше начала.")
        return cleaned


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    form = EventAdminForm
    list_display = ("title", "starts_at", "format", "event_status", "registration_status", "is_demo")
    list_filter = ("event_status", "registration_status", "format", "is_demo", "starts_at")
    search_fields = ("title", "direction", "venue", "source_id")
    date_hierarchy = "starts_at"
    ordering = ("starts_at", "source_id")
    list_per_page = 50
    readonly_fields = ("cover_preview",)
    fieldsets = (
        ("Основное", {"fields": ("source_id", "title", "direction", "event_type")}),
        ("Время и место", {"fields": ("starts_at", "ends_at", "format", "city", "venue")}),
        ("Участие и регистрация", {"fields": (
            "event_status", "registration_status", "registration_deadline", "registration_url",
            "audience", "access", "price_type",
        )}),
        ("Описание", {"fields": ("short_description", "description", "description_long", "program_demo")}),
        ("Изображения", {"fields": ("promo_image", "cover_preview", "images")}),
        ("Источник", {"fields": ("source_url", "is_demo")}),
    )

    actions = ("mark_moved", "mark_finished", "cancel", "close_registration", "copy")

    def report(self, request, outcome, count):
        self.message_user(request, f"{outcome} мероприятий: {count}")

    @admin.action(description="Отметить перенесёнными")
    def mark_moved(self, request, queryset):
        self.report(request, "Перенесено", queryset.update(event_status=Event.Status.MOVED))

    @admin.action(description="Отметить завершёнными")
    def mark_finished(self, request, queryset):
        self.report(request, "Завершено", queryset.update(event_status=Event.Status.FINISHED))

    @admin.action(description="Отменить")
    def cancel(self, request, queryset):
        self.report(request, "Отменено", queryset.update(event_status=Event.Status.CANCELLED))

    @admin.action(description="Закрыть регистрацию")
    def close_registration(self, request, queryset):
        self.report(request, "Регистрация закрыта у", queryset.update(registration_status=Event.Registration.CLOSED))

    @admin.action(description="Скопировать")
    def copy(self, request, queryset):
        for event in queryset:
            event.source_id = new_event_id()
            event.title = f"{event.title} (копия)"
            event.event_status = Event.Status.PLANNED
            event.full_clean()
            event.save(force_insert=True)
        self.report(request, "Скопировано", len(queryset))

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "source_id") if obj else self.readonly_fields

    def save_model(self, request, obj, form, change):
        if not obj.source_id:
            obj.source_id = new_event_id()
        super().save_model(request, obj, form, change)

    def view_on_site(self, obj):
        return f"{settings.SITE_URL}/events/{obj.source_id}"

    @admin.display(description="Превью обложки")
    def cover_preview(self, obj):
        try:
            validate_image_url(obj.promo_image)
        except ValidationError:
            return "—"
        # Site paths (/event-covers/…) live on the frontend, not on the admin host.
        src = f"{settings.SITE_URL}{obj.promo_image}" if obj.promo_image.startswith("/") else obj.promo_image
        return format_html('<img src="{}" alt="" style="max-width: 320px; max-height: 180px; border-radius: 8px">', src)


@admin.register(EventRegistration)
class EventRegistrationAdmin(admin.ModelAdmin):
    list_display = ("__str__", "event", "event_type", "created_at")
    ordering = ("-created_at", "-pk")
    list_filter = ("event__event_type",)
    list_select_related = ("event",)
    readonly_fields = ("created_at",)

    @admin.display(description="Тип мероприятия", ordering="event__event_type")
    def event_type(self, registration):
        return registration.event.event_type
