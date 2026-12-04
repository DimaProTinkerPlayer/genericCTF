from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsAdminOrReadOnly(BasePermission):
    message = "Цю дію може виконати лише адміністратор."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_staff)


class IsAuthorOrAdmin(BasePermission):
    message = "Змінювати може лише автор або адміністратор."

    def has_object_permission(self, request, view, obj):
        return obj.author_id == request.user.id or request.user.is_staff


class IsOrganizer(BasePermission):
    message = "Цю дію може виконати лише організатор."

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        return user.role == user.Role.ORGANIZER or user.is_staff
