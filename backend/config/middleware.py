from zoneinfo import ZoneInfo

from django.utils import timezone


MOSCOW = ZoneInfo("Europe/Moscow")


def moscow_time_for_admin(get_response):
    """Shows and accepts event times in Moscow inside the admin; the API keeps the project time zone."""
    def middleware(request):
        if not request.path_info.startswith("/admin/"):
            return get_response(request)
        timezone.activate(MOSCOW)
        try:
            return get_response(request)
        finally:
            timezone.deactivate()

    return middleware
