import logging

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()

ME_URL = reverse("accounts:me")


def role_url(pk):
    return reverse("user_role", args=[pk])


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


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
def test_me_returns_role(organizer):
    response = client_for(organizer).get(ME_URL)

    assert response.status_code == 200
    assert response.data["role"] == "organizer"
    assert response.data["is_staff"] is False


@pytest.mark.django_db
def test_admin_makes_user_organizer(admin, player, caplog):
    with caplog.at_level(logging.INFO):
        response = client_for(admin).patch(role_url(player.id), {"role": "organizer"}, format="json")

    assert response.status_code == 200
    assert response.data == {"id": player.id, "username": "player", "role": "organizer"}
    player.refresh_from_db()
    assert player.role == User.Role.ORGANIZER
    assert f"changed role of user id={player.id} to organizer" in caplog.text


@pytest.mark.django_db
def test_admin_returns_organizer_to_user(admin, organizer):
    response = client_for(admin).patch(role_url(organizer.id), {"role": "user"}, format="json")

    assert response.status_code == 200
    organizer.refresh_from_db()
    assert organizer.role == User.Role.USER


@pytest.mark.django_db
def test_change_role_without_token(player):
    response = APIClient().patch(role_url(player.id), {"role": "organizer"}, format="json")

    assert response.status_code == 401
    assert response.data["fields"] == {}
    player.refresh_from_db()
    assert player.role == User.Role.USER


@pytest.mark.django_db
@pytest.mark.parametrize("user_fixture", ["player", "organizer"])
def test_change_role_forbidden_for_not_admin(request, player, user_fixture):
    user = request.getfixturevalue(user_fixture)

    response = client_for(user).patch(role_url(player.id), {"role": "organizer"}, format="json")

    assert response.status_code == 403
    assert response.data == {"error": "Цю дію може виконати лише адміністратор.", "fields": {}}
    player.refresh_from_db()
    assert player.role == User.Role.USER


@pytest.mark.django_db
def test_change_role_invalid_value(admin, player):
    response = client_for(admin).patch(role_url(player.id), {"role": "superuser"}, format="json")

    assert response.status_code == 400
    assert "role" in response.data["fields"]


@pytest.mark.django_db
def test_change_role_without_role(admin, player):
    response = client_for(admin).patch(role_url(player.id), {}, format="json")

    assert response.status_code == 400
    assert "role" in response.data["fields"]


@pytest.mark.django_db
def test_change_role_unknown_user(admin):
    response = client_for(admin).patch(role_url(9999), {"role": "organizer"}, format="json")

    assert response.status_code == 404
    assert response.data == {"error": "Користувача не знайдено.", "fields": {}}


@pytest.mark.django_db
def test_change_role_ignores_username(admin, player):
    response = client_for(admin).patch(role_url(player.id), {"role": "organizer", "username": "hacker"}, format="json")

    assert response.status_code == 200
    player.refresh_from_db()
    assert player.username == "player"
