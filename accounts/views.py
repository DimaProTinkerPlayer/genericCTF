import logging

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .permissions import IsAdminOrReadOnly
from .serializers import MeSerializer, RegisterSerializer, UserRoleSerializer

User = get_user_model()

logger = logging.getLogger(__name__)


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            logger.warning("Registration rejected, invalid fields: %s", list(serializer.errors))
            raise ValidationError(serializer.errors)

        user = serializer.save()
        logger.info("New user registered, id=%s", user.id)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            logger.warning("Failed login attempt, username=%s", request.data.get("username"))
            raise AuthenticationFailed("Неправильний username або пароль.")

        logger.info("Successful login, username=%s", request.data.get("username"))
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = MeSerializer(request.user)
        return Response(serializer.data)


class UserRoleView(APIView):
    permission_classes = [IsAdminOrReadOnly]

    def get_object(self, pk):
        user = User.objects.filter(pk=pk).first()
        if user is None:
            raise NotFound("Користувача не знайдено.")
        return user

    def patch(self, request, pk):
        user = self.get_object(pk)
        serializer = UserRoleSerializer(user, data=request.data)
        if not serializer.is_valid():
            logger.warning("Role change rejected, invalid fields: %s", list(serializer.errors))
            raise ValidationError(serializer.errors)

        serializer.save()
        logger.info("Admin id=%s changed role of user id=%s to %s", request.user.id, user.id, user.role)
        return Response(serializer.data)
