from django.urls import path
from events.api import event_list

from .views import health


urlpatterns = [path("api/health/", health), path("api/events/", event_list)]
