import math

from django.db.models import Count, F, OuterRef, Q, Subquery

from .models import Submission

MINIMUM_RATIO = 0.2
DECAY_SOLVES = 20
FIRST_BLOOD_BONUS_RATIO = 0.1


def challenge_points(initial, solves):
    minimum = max(1, math.ceil(initial * MINIMUM_RATIO))
    decayed = min(max(solves - 1, 0), DECAY_SOLVES)
    value = initial - (initial - minimum) * decayed**2 / DECAY_SOLVES**2
    return max(minimum, math.ceil(value))


def first_blood_bonus(initial):
    return math.ceil(initial * FIRST_BLOOD_BONUS_RATIO)


def with_scoring(challenges):
    first_solve = (
        Submission.objects.filter(challenge=OuterRef("pk"), is_correct=True, user__is_staff=False)
        .exclude(user=OuterRef("author"))
        .order_by("created_at", "id")
    )
    counted = Q(submissions__is_correct=True, submissions__user__is_staff=False) & ~Q(submissions__user=F("author"))
    return challenges.annotate(
        solves=Count("submissions", filter=counted),
        first_blood_user_id=Subquery(first_solve.values("user_id")[:1]),
        first_blood_username=Subquery(first_solve.values("user__username")[:1]),
        first_blood_at=Subquery(first_solve.values("created_at")[:1]),
    )
