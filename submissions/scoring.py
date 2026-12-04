from django.db.models import Count, F, OuterRef, Q, Subquery

from .models import Submission

FIRST_BLOOD_BONUS = 50


def solve_points(points, is_first_blood):
    return points + (FIRST_BLOOD_BONUS if is_first_blood else 0)


def with_scoring(challenges):
    first_solve = (
        Submission.objects.filter(challenge=OuterRef("pk"), is_correct=True, user__is_staff=False)
        .exclude(user=OuterRef("author"))
        .order_by("created_at", "id")
    )
    counted = Q(submissions__is_correct=True, submissions__user__is_staff=False) & ~Q(submissions__user=F("author"))
    return challenges.annotate(
        solves=Count("submissions__user", filter=counted, distinct=True),
        first_blood_user_id=Subquery(first_solve.values("user_id")[:1]),
        first_blood_username=Subquery(first_solve.values("user__username")[:1]),
        first_blood_at=Subquery(first_solve.values("created_at")[:1]),
    )
