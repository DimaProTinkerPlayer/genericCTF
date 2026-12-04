from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework.test import APIRequestFactory

from accounts.permissions import IsAdminOrReadOnly, IsAuthorOrAdmin, IsOrganizer

User = get_user_model()

factory = APIRequestFactory()


def make_request(method, user):
    request = getattr(factory, method)("/")
    request.user = user
    return request


@pytest.fixture
def player():
    return User.objects.create_user(username="player", email="player@example.com", password="StrongPass123")


@pytest.fixture
def organizer():
    return User.objects.create_user(
        username="organizer", email="organizer@example.com", password="StrongPass123", role=User.Role.ORGANIZER
    )


@pytest.fixture
def admin():
    return User.objects.create_user(
        username="admin", email="admin@example.com", password="StrongPass123", is_staff=True
    )


@pytest.mark.django_db
def test_new_user_has_role_user(player):
    assert player.role == User.Role.USER


@pytest.mark.django_db
@pytest.mark.parametrize("user_fixture", ["player", "organizer", "admin"])
def test_admin_or_read_only_allows_get_for_everyone(request, user_fixture):
    user = request.getfixturevalue(user_fixture)

    assert IsAdminOrReadOnly().has_permission(make_request("get", user), None)


def test_admin_or_read_only_allows_get_for_anonymous():
    assert IsAdminOrReadOnly().has_permission(make_request("get", AnonymousUser()), None)


@pytest.mark.django_db
@pytest.mark.parametrize(("user_fixture", "expected"), [("player", False), ("organizer", False), ("admin", True)])
def test_admin_or_read_only_on_post(request, user_fixture, expected):
    user = request.getfixturevalue(user_fixture)

    assert IsAdminOrReadOnly().has_permission(make_request("post", user), None) is expected


def test_admin_or_read_only_denies_post_for_anonymous():
    assert IsAdminOrReadOnly().has_permission(make_request("post", AnonymousUser()), None) is False


@pytest.mark.django_db
@pytest.mark.parametrize(("user_fixture", "expected"), [("player", True), ("organizer", False), ("admin", True)])
def test_author_or_admin(request, player, user_fixture, expected):
    user = request.getfixturevalue(user_fixture)
    obj = SimpleNamespace(author_id=player.id)

    assert IsAuthorOrAdmin().has_object_permission(make_request("patch", user), None, obj) is expected


@pytest.mark.django_db
@pytest.mark.parametrize(("user_fixture", "expected"), [("player", False), ("organizer", True), ("admin", True)])
def test_is_organizer(request, user_fixture, expected):
    user = request.getfixturevalue(user_fixture)

    assert IsOrganizer().has_permission(make_request("post", user), None) is expected


def test_is_organizer_denies_anonymous():
    assert IsOrganizer().has_permission(make_request("post", AnonymousUser()), None) is False
