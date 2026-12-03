import logging

from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from accounts.permissions import IsAdminOrReadOnly, IsAuthorOrAdmin
from config.views import LoggedAPIView
from events.exceptions import Conflict

from .models import Category, Challenge
from .pagination import ChallengePagination
from .selectors import filter_challenges, visible_challenges
from .serializers import CategorySerializer, ChallengeFilterSerializer, ChallengeSerializer, ChallengeStatusSerializer

logger = logging.getLogger(__name__)

Status = Challenge.Status
TRANSITIONS = {
    Status.DRAFT: {Status.REVIEW},
    Status.REVIEW: {Status.ACTIVE, Status.REJECTED},
    Status.REJECTED: {Status.REVIEW},
    Status.ACTIVE: set(),
}
ADMIN_ONLY_STATUSES = {Status.ACTIVE, Status.REJECTED}
EDITABLE_STATUSES = {Status.DRAFT, Status.REJECTED}


def category_in_use_response(challenges_count):
    return Response(
        {"error": f"Неможливо видалити категорію, у ній є задачі: {challenges_count}.", "fields": {}},
        status=status.HTTP_409_CONFLICT,
    )


class CategoryList(LoggedAPIView):
    permission_classes = [IsAdminOrReadOnly]

    def get(self, request):
        serializer = CategorySerializer(Category.objects.all(), many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = CategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save()
        logger.info("Category %s created by user %s", category.id, request.user.id)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CategoryDetail(LoggedAPIView):
    permission_classes = [IsAdminOrReadOnly]

    def get_category(self, pk):
        try:
            return Category.objects.get(pk=pk)
        except Category.DoesNotExist:
            raise NotFound("Категорію не знайдено.") from None

    def get(self, request, pk):
        return Response(CategorySerializer(self.get_category(pk)).data)

    def patch(self, request, pk):
        category = self.get_category(pk)
        serializer = CategorySerializer(category, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        logger.info("Category %s updated by user %s", pk, request.user.id)
        return Response(serializer.data)

    def delete(self, request, pk):
        category = self.get_category(pk)
        challenges_count = category.challenges.count()
        if challenges_count:
            return category_in_use_response(challenges_count)

        try:
            category.delete()
        except ProtectedError:
            # задачу могли додати між count() і delete()
            return category_in_use_response(category.challenges.count())

        logger.info("Category %s deleted by user %s", pk, request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChallengeList(LoggedAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get(self, request):
        filters = ChallengeFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        challenges = filter_challenges(visible_challenges(request.user), filters.validated_data)

        paginator = ChallengePagination()
        page = paginator.paginate_queryset(challenges, request, view=self)
        return paginator.get_paginated_response(ChallengeSerializer(page, many=True).data)

    def post(self, request):
        serializer = ChallengeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge = serializer.save(author=request.user)
        logger.info("Challenge %s created by user %s", challenge.id, request.user.id)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


def get_visible_challenge(user, pk):
    try:
        return visible_challenges(user).get(pk=pk)
    except Challenge.DoesNotExist:
        raise NotFound("Задачу не знайдено.") from None


class ChallengeDetail(LoggedAPIView):
    permission_classes = [IsAuthenticatedOrReadOnly, IsAuthorOrAdmin]

    def get_challenge(self, pk):
        return get_visible_challenge(self.request.user, pk)

    def get(self, request, pk):
        return Response(ChallengeSerializer(self.get_challenge(pk)).data)

    def patch(self, request, pk):
        challenge = self.get_challenge(pk)
        self.check_object_permissions(request, challenge)
        if not request.user.is_staff and challenge.status not in EDITABLE_STATUSES:
            raise Conflict("Редагувати можна лише чернетку або відхилену задачу.")
        serializer = ChallengeSerializer(challenge, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        logger.info("Challenge %s updated by user %s", pk, request.user.id)
        return Response(serializer.data)

    def delete(self, request, pk):
        challenge = self.get_challenge(pk)
        self.check_object_permissions(request, challenge)
        if not request.user.is_staff and challenge.status not in EDITABLE_STATUSES:
            raise PermissionDenied("Видалити задачу на модерації або опубліковану може лише адміністратор.")
        challenge.delete()
        logger.info("Challenge %s deleted by user %s", pk, request.user.id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChallengeStatus(LoggedAPIView):
    permission_classes = [IsAuthenticated, IsAuthorOrAdmin]

    def patch(self, request, pk):
        challenge = get_visible_challenge(request.user, pk)
        self.check_object_permissions(request, challenge)
        serializer = ChallengeStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]

        if new_status in ADMIN_ONLY_STATUSES and not request.user.is_staff:
            raise PermissionDenied("Опублікувати або відхилити задачу може лише адміністратор.")
        if new_status not in TRANSITIONS[challenge.status]:
            raise Conflict(
                f"Неможливо змінити статус з «{challenge.get_status_display()}» на «{Status(new_status).label}»."
            )

        old_status = challenge.status
        challenge.status = new_status
        challenge.save(update_fields=["status"])
        logger.info("Challenge %s status %s -> %s by user %s", pk, old_status, new_status, request.user.id)
        return Response(ChallengeSerializer(challenge).data)
