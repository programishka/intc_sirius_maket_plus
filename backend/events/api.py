from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Event


class EventCardSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="source_id")

    class Meta:
        model = Event
        fields = (
            "id", "title", "direction", "event_type", "starts_at", "ends_at",
            "format", "city", "venue", "event_status", "registration_status",
            "audience", "access", "price_type", "registration_deadline", "registration_url", "is_demo",
            "short_description", "images", "promo_image",
        )


@api_view(["GET"])
def event_list(request):
    raw_limit = request.query_params.get("limit", "10")
    if raw_limit not in {str(number) for number in range(1, 11)}:
        return Response({"limit": "Укажите целое число от 1 до 10."}, status=400)
    events = Event.objects.filter(event_status__in=(Event.Status.PLANNED, Event.Status.MOVED))
    cards = events.order_by("starts_at", "source_id")[:int(raw_limit)]
    return Response(EventCardSerializer(cards, many=True).data)


class EventDetailsSerializer(EventCardSerializer):
    class Meta(EventCardSerializer.Meta):
        fields = (*EventCardSerializer.Meta.fields, "description", "description_long", "program_demo", "source_url")


@api_view(["GET"])
def event_detail(request, source_id):
    event = get_object_or_404(Event, source_id=source_id)
    return Response(EventDetailsSerializer(event).data)
