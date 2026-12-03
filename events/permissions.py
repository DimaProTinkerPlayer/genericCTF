import logging

from rest_framework import permissions
from rest_framework.permissions import SAFE_METHODS

logger = logging.getLogger(__name__)


class IsOrganizerOrAdminOrReadOnly(permissions.BasePermission):
    message = "Змінювати може лише організатор змагання або адміністратор."

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        allowed = obj.organizer == request.user or request.user.is_staff
        if not allowed:
            logger.warning("User %s can't change event %s", request.user.id, obj.id)

        return allowed
