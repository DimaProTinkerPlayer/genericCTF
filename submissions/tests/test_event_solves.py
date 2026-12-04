from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone

from events.models import Event
from submissions.models import Submission

from .conftest import FLAG


def submit(client, challenge):
    return client.post(f"/api/v1/challenges/{challenge.id}/submissions/", {"flag": FLAG}, format="json")


@pytest.fixture
def make_event(admin_user):  # noqa: F811
    def make(start, end):
        now = timezone.now()
        return Event.objects.create(title="CTF", start=now + start, end=now + end, organizer=admin_user)

    return make


@pytest.mark.django_db
def test_practice_solve_does_not_block_event(roles, user, challenge, make_event):
    submit(roles["user"], challenge)
    event = make_event(-timedelta(hours=1), timedelta(hours=1))
    event.challenges.add(challenge)

    response = submit(roles["user"], challenge)

    assert response.status_code == 201
    assert response.data == {"correct": True}
    assert Submission.objects.filter(user=user, is_correct=True, event=event).count() == 1
    assert Submission.objects.filter(user=user, is_correct=True, event=None).count() == 1


@pytest.mark.django_db
def test_event_solved_twice_returns_409(roles, challenge, make_event):
    event = make_event(-timedelta(hours=1), timedelta(hours=1))
    event.challenges.add(challenge)
    submit(roles["user"], challenge)

    response = submit(roles["user"], challenge)

    assert response.status_code == 409
    assert Submission.objects.count() == 1


@pytest.mark.django_db
def test_solve_outside_event_goes_to_practice(roles, challenge, make_event):
    event = make_event(-timedelta(days=2), -timedelta(days=1))
    event.challenges.add(challenge)

    submit(roles["user"], challenge)

    assert Submission.objects.get().event is None


@pytest.mark.django_db
def test_one_correct_solve_per_event_in_database(user, challenge, make_event):
    event = make_event(-timedelta(hours=1), timedelta(hours=1))
    Submission.objects.create(user=user, challenge=challenge, is_correct=True)
    Submission.objects.create(user=user, challenge=challenge, event=event, is_correct=True)

    with pytest.raises(IntegrityError):
        Submission.objects.create(user=user, challenge=challenge, event=event, is_correct=True)


@pytest.mark.django_db
def test_solves_count_user_once(roles, user, challenge, make_event):
    submit(roles["user"], challenge)
    event = make_event(-timedelta(hours=1), timedelta(hours=1))
    event.challenges.add(challenge)
    submit(roles["user"], challenge)

    response = roles["user"].get(f"/api/v1/challenges/{challenge.id}/")

    assert response.data["solves"] == 1
