import re
import logging

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .exceptions import Conflict
from .models import Event

logger = logging.getLogger(__name__)

DISCORD_WEBHOOK_RE = re.compile(r"https://(discord|discordapp)\.com/api/webhooks/\d+/[\w-]+")


class OrganizerSerializer(serializers.ModelSerializer):
    class Meta:
        model = get_user_model()
        fields = ["id", "username"]


class EventSerializer(serializers.ModelSerializer):
    organizer = OrganizerSerializer(read_only=True)

    class Meta:
        model = Event
        fields = [
            "id",
            "title",
            "description",
            "start",
            "end",
            "organizer",
            "discord_webhook",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def validate_discord_webhook(self, value: str):
        if value and not DISCORD_WEBHOOK_RE.fullmatch(value):
            raise serializers.ValidationError("Невалідна адреса діскорд вебхуку")
        return value

    def validate(self, attrs):
        now = timezone.now()
        user_id = self.context["request"].user.id

        if self.instance is not None and self.instance.end <= now:
            logger.warning("User %s tried to change finished event %s", user_id, self.instance.id)
            raise Conflict("Змагання вже завершилось, змінювати його неможливо.")

        if self.instance is not None and "end" in attrs and attrs["end"] < now:
            raise serializers.ValidationError({"end": "Не можна завершити змагання раніше, ніж зараз."})

        start = attrs.get("start", self.instance.start if self.instance else None)
        end = attrs.get("end", self.instance.end if self.instance else None)

        if (
            self.instance is not None
            and "start" in attrs
            and attrs["start"] != self.instance.start
            and self.instance.start <= now
        ):
            logger.warning("User %s tried to change start of started event %s", user_id,
                           self.instance.id)
            raise Conflict("Час початку неможливо змінити, тому що змагання вже розпочалося.")

        if self.instance is None and end <= now:
            raise serializers.ValidationError({"end": "Значення end мусить бути пізніше ніж теперішній час"})

        if start >= end:
            raise serializers.ValidationError({"end": "Неможливі значення початку та закінчення змагання."})

        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is None or (request.user != instance.organizer and not request.user.is_staff):
            data.pop("discord_webhook")
        return data
