from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .filters import InvalidParameter, filter_options, filtered_events, parse_event_filter, parse_limit
from .models import Category, Event


class EventCardSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="source_id")
    category = serializers.SerializerMethodField()
    category_color = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = (
            "id", "title", "direction", "category", "category_color", "event_type", "starts_at", "ends_at",
            "format", "city", "venue", "event_status", "registration_status",
            "audience", "access", "price_type", "registration_deadline", "registration_url", "is_demo",
            "short_description", "images", "promo_image",
        )

    def get_category(self, event):
        return event.category.slug if event.category_id is not None else Category.Color.NEUTRAL

    def get_category_color(self, event):
        return event.category.color if event.category_id is not None else Category.Color.NEUTRAL


@api_view(["GET"])
def event_list(request):
    try:
        limit = parse_limit(request.query_params)
        event_filter = parse_event_filter(request.query_params)
    except InvalidParameter as error:
        return Response({error.name: error.message}, status=400)
    cards = filtered_events(event_filter).select_related("category")[:limit]
    return Response(EventCardSerializer(cards, many=True).data)


@api_view(["GET"])
def event_filter_options(request):
    return Response(filter_options())


@api_view(["GET"])
def event_categories(request):
    return Response(list(Category.objects.values("slug", "name", "color")))


class EventDetailsSerializer(EventCardSerializer):
    class Meta(EventCardSerializer.Meta):
        fields = (*EventCardSerializer.Meta.fields, "description", "description_long", "program_demo", "source_url")


@api_view(["GET"])
def event_detail(request, source_id):
    event = get_object_or_404(Event.objects.select_related("category"), source_id=source_id)
    return Response(EventDetailsSerializer(event).data)
