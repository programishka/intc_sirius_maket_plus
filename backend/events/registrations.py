import json
import re

from django import forms
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .models import Event, EventRegistration


# An ASCII mailbox with dot-separated atoms and DNS labels, also used by the browser form.
ATOM = r"[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+"
LABEL = r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
MAILBOX = re.compile(rf"{ATOM}(?:\.{ATOM})*@{LABEL}(?:\.{LABEL})*")


# Match String.prototype.trim() in the registration dialog, including a pasted BOM.
EDGE_WHITESPACE = (
    "\t\n\v\f\r \xa0\u1680"
    + "".join(chr(cp) for cp in range(0x2000, 0x200B))
    + "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


class InputString(forms.CharField):
    def to_python(self, value):
        if value is None:
            return ""
        if not isinstance(value, str):
            raise forms.ValidationError("Введите текст.")
        if re.search(r"[\ud800-\udfff]", value):
            raise forms.ValidationError("Введите корректный текст.")
        return value.strip(EDGE_WHITESPACE)


class RegistrationForm(forms.Form):
    firstName = InputString(max_length=100)
    lastName = InputString(max_length=100)
    email = InputString(max_length=254)
    phone = InputString()
    category = InputString(max_length=100)

    def clean_email(self):
        value = self.cleaned_data["email"]
        if not MAILBOX.fullmatch(value):
            raise forms.ValidationError("Проверьте адрес электронной почты.")
        return value.lower()

    def clean_phone(self):
        value = self.cleaned_data["phone"]
        if not re.fullmatch(r"\+?[0-9 ()-]+", value) or not 7 <= sum(c.isdigit() for c in value) <= 15:
            raise forms.ValidationError("Введите номер от 7 до 15 цифр.")
        return value


@require_POST
def register_for_event(request, source_id):
    if request.content_type != "application/json":
        return JsonResponse({"error": "Ожидается JSON."}, status=415)
    try:
        payload = json.loads(request.body)
    except (ValueError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        return JsonResponse({"error": "Ожидается объект JSON."}, status=400)
    form = RegistrationForm(payload)
    if not form.is_valid():
        return JsonResponse({"errors": dict(form.errors)}, status=400)
    return save_registration(source_id, request.user, form.cleaned_data)


@transaction.atomic
def save_registration(source_id, user, fields):
    event = Event.objects.select_for_update().filter(pk=source_id).first()
    if event is None:
        return JsonResponse({"error": "Мероприятие не найдено."}, status=404)
    if (event.registration_status != Event.Registration.OPEN or event.registration_url
            or event.event_status not in (Event.Status.PLANNED, Event.Status.MOVED)):
        return JsonResponse({"code": "registration_unavailable", "error": "Регистрация недоступна."}, status=409)
    _, created = EventRegistration.objects.get_or_create(
        event=event, email__iexact=fields["email"],
        defaults={"email": fields["email"], "first_name": fields["firstName"], "last_name": fields["lastName"],
                  "phone": fields["phone"], "category": fields["category"], "user": user if user.is_authenticated else None},
    )
    if not created:
        return JsonResponse({"code": "already_registered", "error": "Заявка с таким адресом уже принята."}, status=409)
    return JsonResponse({"status": "accepted"}, status=201)
