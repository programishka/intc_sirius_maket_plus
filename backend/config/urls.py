from django.contrib import admin
from django.urls import path
from events.api import event_categories, event_detail, event_filter_options, event_list

from events.registrations import register_for_event

from .views import health
from . import account


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/events/", event_list),
    path("api/events/<str:source_id>/", event_detail),
    path("api/events/<str:source_id>/registrations/", register_for_event),
    path("api/event-filters/", event_filter_options),
    path("api/event-categories/", event_categories),
    path("api/auth/me/", account.me),
    path("api/auth/login/", account.sign_in),
    path("api/auth/logout/", account.sign_out),
]
