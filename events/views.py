import logging

from rest_framework.exceptions import NotFound
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.status import HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.views import APIView

from accounts.permissions import IsOrganizer
from challenges.models import Challenge

from .exceptions import Conflict
from .models import Event
from .permissions import IsOrganizerOrAdminOrReadOnly
from .serializers import AddEventChallengeSerializer, EventChallengeSerializer, EventSerializer

logger = logging.getLogger(__name__)


class EventList(APIView):
    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [AllowAny()]
        return [IsOrganizer()]

    def get(self, request):
        events = Event.objects.select_related("organizer")
        serializer = EventSerializer(events, many=True, context={"request": request})
        return Response(serializer.data)

    def post(self, request):
        serializer = EventSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        event = serializer.save(organizer=request.user)
        logger.info("Event %s created by user %s", event.id, request.user.id)
        return Response(serializer.data, status=HTTP_201_CREATED)


class EventDetail(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly, IsOrganizerOrAdminOrReadOnly]

    def get_event(self, pk):
        try:
            event = Event.objects.select_related("organizer").get(pk=pk)
        except Event.DoesNotExist:
            raise NotFound("Змагання не знайдено.") from None

        self.check_object_permissions(self.request, event)
        return event

    def get(self, request, pk):
        event = self.get_event(pk)
        return Response(EventSerializer(event, context={"request": request}).data)

    def patch(self, request, pk):
        event = self.get_event(pk)

        serializer = EventSerializer(event, data=request.data, partial=True, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        logger.info("Event %s updated by user %s", pk, request.user.id)
        return Response(serializer.data)

    def delete(self, request, pk):
        event = self.get_event(pk)

        if event.has_started():
            logger.warning("User %s tried to delete started event %s", request.user.id, event.id)
            raise Conflict("Змагання вже почалося, видалити його неможливо")

        logger.info("Event %s deleted by user %s", pk, request.user.id)
        event.delete()
        return Response(status=HTTP_204_NO_CONTENT)


def get_event_or_404(pk):
    try:
        return Event.objects.select_related("organizer").get(pk=pk)
    except Event.DoesNotExist:
        raise NotFound("Змагання не знайдено.") from None


def can_manage(user, event):
    return user.is_staff or event.organizer_id == user.id


class EventChallengeList(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly, IsOrganizerOrAdminOrReadOnly]

    def get(self, request, pk):
        event = get_event_or_404(pk)
        challenges = event.challenges.select_related("category")

        if not can_manage(request.user, event):
            challenges = challenges.filter(status=Challenge.Status.ACTIVE)
            if not (request.user.is_authenticated and event.is_running()):
                challenges = challenges.filter(is_private=False)

        return Response(EventChallengeSerializer(challenges, many=True).data)

    def post(self, request, pk):
        event = get_event_or_404(pk)
        self.check_object_permissions(request, event)

        serializer = AddEventChallengeSerializer(data=request.data, context={"request": request, "event": event})
        serializer.is_valid(raise_exception=True)
        challenge = serializer.validated_data["challenge"]

        event.challenges.add(challenge)
        logger.info("Challenge %s added to event %s by user %s", challenge.id, event.id, request.user.id)
        return Response(EventChallengeSerializer(challenge).data, status=HTTP_201_CREATED)


class EventChallengeDetail(APIView):
    permission_classes = [IsAuthenticated, IsOrganizerOrAdminOrReadOnly]

    def delete(self, request, pk, challenge_pk):
        event = get_event_or_404(pk)
        self.check_object_permissions(request, event)

        if event.has_started():
            logger.warning("User %s tried to change challenges of started event %s", request.user.id, event.id)
            raise Conflict("Змагання вже почалося, змінювати його задачі не можна")

        challenge = event.challenges.filter(pk=challenge_pk).first()
        if challenge is None:
            raise NotFound("Задачі немає в цьому змаганні")

        event.challenges.remove(challenge)
        logger.info("Challenge %s removed from event %s by user %s", challenge.id, event.id, request.user.id)
        return Response(status=HTTP_204_NO_CONTENT)
