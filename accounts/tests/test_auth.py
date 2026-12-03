import logging

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()

TOKEN_URL = reverse("accounts:token")
REFRESH_URL = reverse("accounts:token_refresh")
LOGOUT_URL = reverse("accounts:logout")
ME_URL = reverse("accounts:me")


@pytest.fixture
def user():
    return User.objects.create_user(username="player1", email="player1@example.com", password="StrongPass123")


@pytest.fixture
def tokens(user):
    response = APIClient().post(TOKEN_URL, {"username": "player1", "password": "StrongPass123"}, format="json")
    return response.data


@pytest.mark.django_db
def test_login_returns_access_and_refresh(user):
    response = APIClient().post(TOKEN_URL, {"username": "player1", "password": "StrongPass123"}, format="json")

    assert response.status_code == 200
    assert "access" in response.data
    assert "refresh" in response.data


@pytest.mark.django_db
def test_login_wrong_password(user, caplog):
    with caplog.at_level(logging.WARNING):
        response = APIClient().post(TOKEN_URL, {"username": "player1", "password": "WrongPass123"}, format="json")

    assert response.status_code == 401
    assert response.data == {"error": "Неправильний username або пароль.", "fields": {}}
    assert "Невдала спроба входу, username=player1" in caplog.text
    assert "WrongPass123" not in caplog.text


@pytest.mark.django_db
def test_login_unknown_user():
    response = APIClient().post(TOKEN_URL, {"username": "nobody", "password": "StrongPass123"}, format="json")

    assert response.status_code == 401
    assert response.data["error"] == "Неправильний username або пароль."


@pytest.mark.django_db
def test_login_without_fields():
    response = APIClient().post(TOKEN_URL, {}, format="json")

    assert response.status_code == 400
    assert set(response.data["fields"]) == {"username", "password"}


@pytest.mark.django_db
def test_refresh_returns_new_tokens(tokens):
    response = APIClient().post(REFRESH_URL, {"refresh": tokens["refresh"]}, format="json")

    assert response.status_code == 200
    assert "access" in response.data
    assert response.data["refresh"] != tokens["refresh"]


@pytest.mark.django_db
def test_old_refresh_does_not_work_after_rotation(tokens):
    client = APIClient()
    client.post(REFRESH_URL, {"refresh": tokens["refresh"]}, format="json")

    response = client.post(REFRESH_URL, {"refresh": tokens["refresh"]}, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_refresh_with_invalid_token():
    response = APIClient().post(REFRESH_URL, {"refresh": "abc"}, format="json")

    assert response.status_code == 401
    assert response.data == {"error": "Токен недійсний або прострочений.", "fields": {}}


@pytest.mark.django_db
def test_logout_then_refresh_returns_401(tokens):
    client = APIClient()
    logout_response = client.post(LOGOUT_URL, {"refresh": tokens["refresh"]}, format="json")

    response = client.post(REFRESH_URL, {"refresh": tokens["refresh"]}, format="json")

    assert logout_response.status_code == 200
    assert response.status_code == 401


@pytest.mark.django_db
def test_logout_with_invalid_token():
    response = APIClient().post(LOGOUT_URL, {"refresh": "abc"}, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_me_returns_current_user(tokens):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])

    response = client.get(ME_URL)

    assert response.status_code == 200
    assert response.data["username"] == "player1"
    assert response.data["email"] == "player1@example.com"
    assert response.data["is_staff"] is False
    assert "password" not in response.data


@pytest.mark.django_db
def test_me_without_token_returns_401():
    response = APIClient().get(ME_URL)

    assert response.status_code == 401
    assert response.data["fields"] == {}


@pytest.mark.django_db
def test_me_with_invalid_token_returns_401():
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer abc")

    response = client.get(ME_URL)

    assert response.status_code == 401
    assert response.data["error"] == "Токен недійсний або прострочений."


@pytest.mark.django_db
def test_me_with_refresh_token_returns_401(tokens):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["refresh"])

    response = client.get(ME_URL)

    assert response.status_code == 401
