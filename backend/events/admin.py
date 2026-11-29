import secrets
from urllib.parse import quote

from django import forms
from django.conf import settings
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils.html import format_html

from .models import Category, Event, EventRegistration, validate_image_url


admin.site.site_header = "ИНТЦ «Сириус» · Администрирование"
admin.site.site_title = "ИНТЦ «Сириус»"
admin.site.index_title = "Управление сайтом"


def insert_with_generated_id(event):
    while True:
        event.source_id = f"admin-{secrets.token_hex(4)}"
        try:
            with transaction.atomic():
                event.save(force_insert=True)
            return
        except IntegrityError:
            if not Event.objects.filter(pk=event.source_id).exists():
                raise


class ImageListField(forms.CharField):
    """The gallery as one address per line instead of a raw JSON list."""
    widget = forms.Textarea(attrs={"rows": 4, "cols": 80})

    def prepare_value(self, value):
        return "\n".join(value) if isinstance(value, list) else value

    def to_python(self, value):
        addresses = []
        for line, raw_address in enumerate((value or "").splitlines(), start=1):
            address = raw_address.strip()
            if not address:
                continue
            try:
                validate_image_url(address)
            except ValidationError as error:
                raise ValidationError(f"Строка {line}: укажите корректный адрес изображения ({address}).") from error
            addresses.append(address)
        return addresses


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

    def clean_source_id(self):
        source_id = self.cleaned_data["source_id"]
        if "/" in source_id or source_id in {".", ".."}:
            raise ValidationError("ID должен быть одним сегментом адреса страницы.")
        return source_id

    def clean(self):
        cleaned = super().clean()
        starts_at, ends_at = cleaned.get("starts_at"), cleaned.get("ends_at")
        if starts_at and ends_at and ends_at < starts_at:
            self.add_error("ends_at", "Окончание не может быть раньше начала.")
        return cleaned


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    form = EventAdminForm
    list_display = ("title", "starts_at", "category", "format", "event_status", "registration_status", "is_demo")
    list_filter = ("category", "event_status", "registration_status", "format", "is_demo", "starts_at")
    list_select_related = ("category",)
    search_fields = ("title", "direction", "venue", "source_id")
    date_hierarchy = "starts_at"
    ordering = ("starts_at", "source_id")
    list_per_page = 50
    readonly_fields = ("cover_preview",)
    fieldsets = (
        ("Основное", {"fields": ("source_id", "title", "direction", "category", "event_type")}),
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

    @admin.action(permissions=["change"], description="Отметить перенесёнными")
    def mark_moved(self, request, queryset):
        self.report(request, "Перенесено", queryset.update(event_status=Event.Status.MOVED))

    @admin.action(permissions=["change"], description="Отметить завершёнными")
    def mark_finished(self, request, queryset):
        self.report(request, "Завершено", queryset.update(event_status=Event.Status.FINISHED))

    @admin.action(permissions=["change"], description="Отменить")
    def cancel(self, request, queryset):
        self.report(request, "Отменено", queryset.update(event_status=Event.Status.CANCELLED))

    @admin.action(permissions=["change"], description="Закрыть регистрацию")
    def close_registration(self, request, queryset):
        self.report(request, "Регистрация закрыта у", queryset.update(registration_status=Event.Registration.CLOSED))

    @admin.action(permissions=["add"], description="Скопировать")
    @transaction.atomic
    def copy(self, request, queryset):
        for event in queryset:
            event.title = f"{event.title} (копия)"
            event.event_status = Event.Status.PLANNED
            event.full_clean(exclude=["source_id"])
            insert_with_generated_id(event)
        self.report(request, "Скопировано", len(queryset))

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "source_id") if obj else self.readonly_fields

    def save_model(self, request, obj, form, change):
        if change:
            super().save_model(request, obj, form, change)
        elif obj.source_id:
            obj.save(force_insert=True)
        else:
            insert_with_generated_id(obj)

    def add_view(self, request, form_url="", extra_context=None):
        try:
            return super().add_view(request, form_url, extra_context)
        except IntegrityError:
            # Another submission can take a manual ID after form validation.
            source_id = request.POST.get("source_id", "").strip()
            if not source_id or not Event.objects.filter(pk=source_id).exists():
                raise
        # Revalidate against the committed row to display Django's field error.
        return super().add_view(request, form_url, extra_context)

    def view_on_site(self, obj):
        return f"{settings.SITE_URL}/events/{quote(obj.source_id, safe='')}"

    @admin.display(description="Превью обложки")
    def cover_preview(self, obj):
        try:
            validate_image_url(obj.promo_image)
        except ValidationError:
            return "—"
        # Site paths (/event-covers/…) live on the frontend, not on the admin host.
        src = f"{settings.SITE_URL}{obj.promo_image}" if obj.promo_image.startswith("/") else obj.promo_image
        return format_html('<img src="{}" alt="" style="max-width: 320px; max-height: 180px; border-radius: 8px">', src)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "color", "order", "event_count")
    list_editable = ("order",)
    prepopulated_fields = {"slug": ("name",)}

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(event_count=Count("events"))

    @admin.display(description="Мероприятий", ordering="event_count")
    def event_count(self, obj):
        return obj.event_count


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
