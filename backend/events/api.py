from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .categories import event_category
from .filters import InvalidParameter, events_in_category, filter_options, filtered_events, parse_event_filter, parse_limit
from .models import Event


class EventCardSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="source_id")
    category = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = (
            "id", "title", "direction", "category", "event_type", "starts_at", "ends_at",
            "format", "city", "venue", "event_status", "registration_status",
            "audience", "access", "price_type", "registration_deadline", "registration_url", "is_demo",
            "short_description", "images", "promo_image",
        )

    def get_category(self, event):
        return event_category(event.direction)


@api_view(["GET"])
def event_list(request):
    try:
        limit = parse_limit(request.query_params)
        event_filter = parse_event_filter(request.query_params)
    except InvalidParameter as error:
        return Response({error.name: error.message}, status=400)
    cards = events_in_category(filtered_events(event_filter), event_filter.category)[:limit]
    return Response(EventCardSerializer(cards, many=True).data)


@api_view(["GET"])
def event_filter_options(request):
    return Response(filter_options())


class EventDetailsSerializer(EventCardSerializer):
    class Meta(EventCardSerializer.Meta):
        fields = (*EventCardSerializer.Meta.fields, "description", "description_long", "program_demo", "source_url")


@api_view(["GET"])
def event_detail(request, source_id):
    event = get_object_or_404(Event, source_id=source_id)
    return Response(EventDetailsSerializer(event).data)
