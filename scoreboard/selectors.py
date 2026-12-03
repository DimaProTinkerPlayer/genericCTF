from django.db.models import Count, Exists, F, Max, OuterRef, Q, Sum, Value

from events.models import Event
from submissions.models import Submission
from submissions.scoring import FIRST_BLOOD_BONUS


def counted_solves(event=None):
    solves = Submission.objects.filter(is_correct=True, user__is_staff=False).exclude(user=F("challenge__author"))
    if event is None:
        during_event = Event.objects.filter(
            challenges=OuterRef("challenge"),
            start__lte=OuterRef("created_at"),
            end__gt=OuterRef("created_at"),
        )
        return solves.exclude(Exists(during_event))
    return solves.filter(
        challenge__events=event,
        created_at__gte=event.start,
        created_at__lt=event.end,
    ).exclude(user=event.organizer)


def scoreboard(event=None):
    solves = counted_solves(event)
    earlier = solves.filter(challenge=OuterRef("challenge")).filter(
        Q(created_at__lt=OuterRef("created_at")) | Q(created_at=OuterRef("created_at"), id__lt=OuterRef("id"))
    )
    return (
        solves.annotate(is_first_blood=~Exists(earlier))
        .values("user_id", "user__username")
        .annotate(
            solved=Count("id"),
            first_bloods=Count("id", filter=Q(is_first_blood=True)),
            last_solve_at=Max("created_at"),
            points=Sum("challenge__points"),
        )
        .annotate(score=F("points") + F("first_bloods") * Value(FIRST_BLOOD_BONUS))
        .order_by("-score", "last_solve_at", "user_id")
    )
