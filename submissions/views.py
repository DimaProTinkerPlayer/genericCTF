import logging

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, Throttled
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from challenges.models import Challenge
from challenges.selectors import visible_challenges
from config.views import LoggedAPIView
from integrations.announcements import announce_first_blood

from .models import Submission
from .serializers import FlagSerializer, SubmissionSerializer

logger = logging.getLogger(__name__)

ALREADY_SOLVED = "Задачу вже розв'язано."


class SubmissionList(LoggedAPIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "submissions"

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def throttled(self, request, wait):
        raise Throttled(wait, detail="Забагато спроб. Спробуйте пізніше.")

    def get_challenge(self, pk, active_only=False):
        challenges = visible_challenges(self.request.user)
        if active_only:
            challenges = challenges.filter(status=Challenge.Status.ACTIVE)
        try:
            return challenges.get(pk=pk)
        except Challenge.DoesNotExist:
            raise NotFound("Задачу не знайдено.") from None

    def get(self, request, pk):
        challenge = self.get_challenge(pk)
        submissions = challenge.submissions.filter(user=request.user)
        return Response(SubmissionSerializer(submissions, many=True).data)

    def post(self, request, pk):
        challenge = self.get_challenge(pk, active_only=True)
        serializer = FlagSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        now = timezone.now()
        event = challenge.events.filter(start__lte=now, end__gt=now).first()

        if challenge.submissions.filter(user=request.user, is_correct=True, event=event).exists():
            return already_solved_response()

        is_correct = challenge.check_flag(serializer.validated_data["flag"])
        try:
            with transaction.atomic():
                submission = Submission.objects.create(
                    user=request.user, challenge=challenge, event=event, is_correct=is_correct
                )
                if is_correct:
                    transaction.on_commit(lambda: announce_first_blood(submission), robust=True)
        except IntegrityError:
            return already_solved_response()

        logger.info(
            "Submission %s: user %s, challenge %s, event %s, correct=%s",
            submission.id,
            request.user.id,
            challenge.id,
            event.id if event else None,
            is_correct,
        )
        return Response({"correct": is_correct}, status=status.HTTP_201_CREATED)


def already_solved_response():
    return Response({"error": ALREADY_SOLVED, "fields": {}}, status=status.HTTP_409_CONFLICT)
