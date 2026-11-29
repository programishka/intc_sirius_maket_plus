import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.csrf import csrf_failure as default_csrf_failure
from django.views.decorators.http import require_GET, require_POST


def session_response(request):
    user = request.user
    identity = None
    if user.is_authenticated:
        identity = {
            "id": user.pk,
            "username": user.get_username(),
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
        }
    return JsonResponse({"user": identity, "csrfToken": get_token(request)})


@never_cache
@require_GET
def me(request):
    return session_response(request)


@never_cache
@require_POST
def sign_in(request):
    if request.content_type != "application/json":
        return JsonResponse({"error": "Ожидается JSON."}, status=415)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        data = None
    if not isinstance(data, dict) or not all(
        isinstance(data.get(key), str) and data[key] for key in ("username", "password")
    ):
        return JsonResponse({"error": "Введите логин и пароль."}, status=400)
    user = authenticate(request, username=data["username"], password=data["password"])
    if user is None:
        return JsonResponse({"error": "Неверный логин или пароль."}, status=401)
    login(request, user)
    return session_response(request)


@never_cache
@require_POST
def sign_out(request):
    logout(request)
    return session_response(request)


@never_cache
def csrf_failure(request, reason=""):
    if not request.path_info.startswith("/api/"):
        return default_csrf_failure(request, reason=reason)
    return JsonResponse({"error": "Обновите сессию и повторите запрос."}, status=403)
