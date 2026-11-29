from django.contrib import admin

from .models import EventRegistration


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
