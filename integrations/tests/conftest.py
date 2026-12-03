from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from challenges.models import Category, Challenge, hash_flag
from events.models import Event

PASSWORD = "omegagoodunhackablepassword"
WEBHOOK = "https://discord.com/api/webhooks/67/super-opsec-token"
FLAG = "CTF{discordantiopsecmove}"


@pytest.fixture
def discord():
    response = MagicMock(status=204)
    response.__enter__.return_value = response
    with patch("integrations.discord.urllib.request.urlopen", return_value=response) as urlopen:
        yield urlopen


@pytest.fixture
def make_user():
    def make(username, is_staff=False):
        return get_user_model().objects.create_user(username=username, password=PASSWORD, is_staff=is_staff)

    return make


@pytest.fixture
def organizer(make_user):
    return make_user("organizer")


@pytest.fixture
def challenge(organizer):
    return Challenge.objects.create(
        title="Secret Live",
        description="супер івент для діскорда",
        category=Category.objects.create(name="web"),
        points=100,
        flag=hash_flag(FLAG),
        author=organizer,
        status=Challenge.Status.ACTIVE,
        is_private=True,
    )


@pytest.fixture
def make_event(organizer):
    def make(start_delta, end_delta, webhook=WEBHOOK, title="Capture Flag CTF Unique"):
        now = timezone.now()
        return Event.objects.create(
            title=title,
            start=now + start_delta,
            end=now + end_delta,
            organizer=organizer,
            discord_webhook=webhook,
        )

    return make


@pytest.fixture
def running_event(make_event, challenge):
    event = make_event(-timedelta(hours=1), timedelta(hours=1))
    event.challenges.add(challenge)
    return event


@pytest.fixture
def client_for():
    def make(user):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
        return client

    return make
