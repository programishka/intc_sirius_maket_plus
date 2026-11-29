from django.urls import path
from events.api import event_detail, event_list

from .views import health
from . import account


urlpatterns = [
    path("api/health/", health),
    path("api/events/", event_list),
    path("api/events/<str:source_id>/", event_detail),
    path("api/auth/me/", account.me),
    path("api/auth/login/", account.sign_in),
    path("api/auth/logout/", account.sign_out),
]
