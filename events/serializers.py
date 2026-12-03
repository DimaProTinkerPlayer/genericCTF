import logging
import re

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from challenges.models import Challenge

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
            logger.warning("User %s tried to change start of started event %s", user_id, self.instance.id)
            raise Conflict("Час початку неможливо змінити, тому що змагання вже розпочалося.")

        if self.instance is None and end <= now:
            raise serializers.ValidationError({"end": "Значення end мусить бути пізніше ніж теперішній час"})

        if start >= end:
            raise serializers.ValidationError({"end": "Неможливі значення початку та закінчення змагання."})

        starts_in_past = "start" in attrs and attrs["start"] < now
        already_started = self.instance is not None and self.instance.start <= now
        if starts_in_past and not already_started:
            raise serializers.ValidationError({"start": "Початок змагання не може бути в минулому"})

        if self.instance is not None and ("start" in attrs or "end" in attrs):
            overlapping = Event.objects.filter(
                challenges__in=self.instance.challenges.all(),
                start__lt=end,
                end__gt=start,
            ).exclude(pk=self.instance.pk)

            if overlapping.exists():
                logger.warning("User %s tried to move event %s onto an overlapping event", user_id, self.instance.id)
                raise Conflict("Нові дати перетинаються з іншим змаганням, у якому є ті самі задачі")

        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is None or (request.user != instance.organizer and not request.user.is_staff):
            data.pop("discord_webhook")
        return data


class EventChallengeSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Challenge
        fields = ["id", "title", "category", "difficulty", "points", "is_private"]


class AddEventChallengeSerializer(serializers.Serializer):
    challenge = serializers.PrimaryKeyRelatedField(queryset=Challenge.objects.filter(status=Challenge.Status.ACTIVE))

    def validate_challenge(self, challenge):
        user = self.context["request"].user
        if challenge.is_private and challenge.author_id != user.id and not user.is_staff:
            raise serializers.ValidationError("Приватну задачу може додати лише її автор")
        return challenge

    def validate(self, attrs):
        event = self.context["event"]
        challenge = attrs["challenge"]

        if event.has_started():
            raise Conflict("Змагання вже почалося, змінювати його задачі неможливо")

        if event.challenges.filter(pk=challenge.pk).exists():
            raise Conflict("Задача вже є в цьому змаганні")

        overlapping = challenge.events.filter(start__lt=event.end, end__gt=event.start)
        if overlapping.exists():
            raise Conflict("Задача вже входить у змагання, яке перетинається в часі з цим")

        return attrs
