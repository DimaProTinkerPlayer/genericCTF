from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from challenges.models import Category, Challenge, hash_flag
from events.models import Event
from submissions.models import Submission

PASSWORD = "omegagoodunhackablepassword"


@pytest.fixture
def now():
    return timezone.now()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_user():
    def make(username, is_staff=False):
        return get_user_model().objects.create_user(username=username, password=PASSWORD, is_staff=is_staff)

    return make


@pytest.fixture
def author(make_user):
    return make_user("author")


@pytest.fixture
def category():
    return Category.objects.create(name="web")


@pytest.fixture
def make_challenge(category, author):
    def make(title="Task", points=100, author_user=None):
        return Challenge.objects.create(
            title=title,
            description="рейтингова задача",
            category=category,
            points=points,
            flag=hash_flag("CTF{elomathc}"),
            author=author_user or author,
            status=Challenge.Status.ACTIVE,
        )

    return make


@pytest.fixture
def solve():
    def make(user, challenge, at, is_correct=True, event=None):
        submission = Submission.objects.create(user=user, challenge=challenge, event=event, is_correct=is_correct)
        Submission.objects.filter(pk=submission.pk).update(created_at=at)
        return submission

    return make


@pytest.fixture
def running_event(make_user, now):
    return Event.objects.create(
        title="Live CTF NOW",
        start=now - timedelta(hours=2),
        end=now + timedelta(hours=2),
        organizer=make_user("organizer"),
    )
