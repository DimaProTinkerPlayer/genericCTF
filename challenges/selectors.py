from django.db.models import Q

from submissions.scoring import with_scoring

from .models import Challenge


def visible_challenges(user):
    challenges = with_scoring(Challenge.objects.select_related("category", "author"))
    if user.is_staff:
        return challenges
    public = Q(status=Challenge.Status.ACTIVE, is_private=False)
    if user.is_authenticated:
        return challenges.filter(public | Q(author=user))
    return challenges.filter(public)


def filter_challenges(challenges, params):
    if search := params.get("search"):
        challenges = challenges.filter(Q(title__icontains=search) | Q(description__icontains=search))
    if category := params.get("category"):
        challenges = challenges.filter(category=category)
    if author := params.get("author"):
        challenges = challenges.filter(author_id=author)
    for field in ("difficulty", "status"):
        if value := params.get(field):
            challenges = challenges.filter(**{field: value})
    ordering = params.get("ordering", "-created_at")
    return challenges.order_by(ordering, "-id")
