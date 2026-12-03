from datetime import timedelta

import pytest
from django.urls import reverse

from challenges.models import Challenge
from events.models import Event

CHALLENGES_URL = reverse("challenges:challenge_list")


def submit_url(challenge_id):
    return reverse("submissions:submission_list", kwargs={"pk": challenge_id})


def list_url(event_id):
    return reverse("events:event_challenges", kwargs={"pk": event_id})


def detail_url(event_id, challenge_id):
    return reverse("events:event_challenge", kwargs={"pk": event_id, "challenge_pk": challenge_id})


@pytest.mark.parametrize(
    "role, expected",
    [("anon", 401), ("other_user", 403), ("organizer", 201), ("admin", 201)],
)
@pytest.mark.django_db
def test_add_permissions(role, expected, roles, future_event, make_challenge):
    challenge = make_challenge()

    response = roles[role].post(list_url(future_event.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == expected
    assert future_event.challenges.filter(pk=challenge.pk).exists() == (expected == 201)


@pytest.mark.django_db
def test_add_own_private_challenge(roles, organizer, future_event, make_challenge):
    challenge = make_challenge(author=organizer, is_private=True)

    response = roles["organizer"].post(list_url(future_event.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == 201
    assert response.data["is_private"] is True


@pytest.mark.django_db
def test_add_foreign_private_challenge(roles, future_event, make_challenge):
    challenge = make_challenge(is_private=True)

    response = roles["organizer"].post(list_url(future_event.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == 400
    assert "challenge" in response.data["fields"]


@pytest.mark.parametrize("status", ["draft", "review", "rejected"])
@pytest.mark.django_db
def test_add_not_active_challenge(status, roles, organizer, future_event, make_challenge):
    challenge = make_challenge(author=organizer, status=status)

    response = roles["organizer"].post(list_url(future_event.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == 400
    assert "challenge" in response.data["fields"]


@pytest.mark.django_db
def test_add_duplicate(roles, future_event, make_challenge):
    challenge = make_challenge()
    future_event.challenges.add(challenge)

    response = roles["organizer"].post(list_url(future_event.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == 409


@pytest.mark.django_db
def test_add_to_started_event(roles, started_event, make_challenge):
    challenge = make_challenge()

    response = roles["organizer"].post(list_url(started_event.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == 409
    assert not started_event.challenges.exists()


@pytest.mark.django_db
def test_add_to_overlapping_event(roles, organizer, future_event, make_challenge):
    challenge = make_challenge()
    future_event.challenges.add(challenge)
    overlapping = Event.objects.create(
        title="evil ctf",
        start=future_event.start + timedelta(hours=1),
        end=future_event.end + timedelta(hours=1),
        organizer=organizer,
    )

    response = roles["organizer"].post(list_url(overlapping.id), {"challenge": challenge.id}, format="json")

    assert response.status_code == 409
    assert not overlapping.challenges.exists()


@pytest.mark.parametrize(
    "role, sees_private",
    [("anon", False), ("other_user", True), ("organizer", True), ("admin", True)],
)
@pytest.mark.django_db
def test_list_running_event(role, sees_private, roles, organizer, started_event, make_challenge):
    public = make_challenge(title="Public")
    private = make_challenge(title="Private", author=organizer, is_private=True)
    started_event.challenges.add(public, private)

    response = roles[role].get(list_url(started_event.id))

    assert response.status_code == 200
    expected = {public.id, private.id} if sees_private else {public.id}
    assert {c["id"] for c in response.data} == expected


@pytest.mark.parametrize(
    "role, sees_private",
    [("anon", False), ("other_user", False), ("organizer", True), ("admin", True)],
)
@pytest.mark.django_db
def test_list_private_hidden_before_start(role, sees_private, roles, organizer, future_event, make_challenge):
    public = make_challenge(title="Public")
    private = make_challenge(title="Private", author=organizer, is_private=True)
    future_event.challenges.add(public, private)

    response = roles[role].get(list_url(future_event.id))

    expected = {public.id, private.id} if sees_private else {public.id}
    assert {c["id"] for c in response.data} == expected


@pytest.mark.django_db
def test_list_private_hidden_after_end(roles, organizer, finished_event, make_challenge):
    private = make_challenge(author=organizer, is_private=True)
    finished_event.challenges.add(private)

    response = roles["other_user"].get(list_url(finished_event.id))

    assert response.data == []


@pytest.mark.django_db
def test_list_event_not_found(api_client):
    response = api_client.get(list_url(6767))

    assert response.status_code == 404


@pytest.mark.parametrize(
    "role, expected",
    [("anon", 401), ("other_user", 403), ("organizer", 204), ("admin", 204)],
)
@pytest.mark.django_db
def test_remove_permissions(role, expected, roles, future_event, make_challenge):
    challenge = make_challenge()
    future_event.challenges.add(challenge)

    response = roles[role].delete(detail_url(future_event.id, challenge.id))

    assert response.status_code == expected
    assert future_event.challenges.filter(pk=challenge.pk).exists() == (expected != 204)
    assert Challenge.objects.filter(pk=challenge.pk).exists()


@pytest.mark.django_db
def test_remove_not_in_event(roles, future_event, make_challenge):
    challenge = make_challenge()

    response = roles["organizer"].delete(detail_url(future_event.id, challenge.id))

    assert response.status_code == 404


@pytest.mark.django_db
def test_remove_from_started_event(roles, started_event, make_challenge):
    challenge = make_challenge()
    started_event.challenges.add(challenge)

    response = roles["organizer"].delete(detail_url(started_event.id, challenge.id))

    assert response.status_code == 409
    assert started_event.challenges.filter(pk=challenge.pk).exists()


@pytest.mark.django_db
def test_move_event_onto_overlap(roles, organizer, future_event, make_challenge):
    challenge = make_challenge()
    future_event.challenges.add(challenge)
    later = Event.objects.create(
        title="Later CTF",
        start=future_event.end + timedelta(days=1),
        end=future_event.end + timedelta(days=2),
        organizer=organizer,
    )
    later.challenges.add(challenge)
    old_start = later.start

    body = {"start": future_event.start.isoformat(), "end": future_event.end.isoformat()}
    response = roles["organizer"].patch(
        reverse("events:individual_event", kwargs={"pk": later.id}), body, format="json"
    )

    assert response.status_code == 409
    later.refresh_from_db()
    assert later.start == old_start


@pytest.mark.django_db
def test_move_event_without_overlap(roles, future_event, make_challenge):
    future_event.challenges.add(make_challenge())
    new_end = future_event.end + timedelta(days=1)

    url = reverse("events:individual_event", kwargs={"pk": future_event.id})
    response = roles["organizer"].patch(url, {"end": new_end.isoformat()}, format="json")

    assert response.status_code == 200


@pytest.mark.parametrize("role, sees_private", [("anon", False), ("user", True)])
@pytest.mark.django_db
def test_private_visible_in_practice_only_while_running(
    role, sees_private, roles, organizer, started_event, make_challenge
):
    private = make_challenge(author=organizer, is_private=True)
    started_event.challenges.add(private)
    client = roles["other_user"] if role == "user" else roles["anon"]

    response = client.get(CHALLENGES_URL)

    assert (private.id in {c["id"] for c in response.data["results"]}) == sees_private


@pytest.mark.django_db
def test_private_hidden_in_practice_outside_event(roles, organizer, future_event, finished_event, make_challenge):
    upcoming = make_challenge(title="Upcoming", author=organizer, is_private=True)
    past = make_challenge(title="Past", author=organizer, is_private=True)
    future_event.challenges.add(upcoming)
    finished_event.challenges.add(past)

    response = roles["other_user"].get(CHALLENGES_URL)

    ids = {c["id"] for c in response.data["results"]}
    assert upcoming.id not in ids
    assert past.id not in ids


@pytest.mark.django_db
def test_challenge_in_several_events_listed_once(roles, started_event, finished_event, make_challenge):
    challenge = make_challenge()
    started_event.challenges.add(challenge)
    finished_event.challenges.add(challenge)
    roles["admin"].post(submit_url(challenge.id), {"flag": "CTF{testtesttest}"}, format="json")
    roles["organizer"].post(submit_url(challenge.id), {"flag": "CTF{testtesttest}"}, format="json")

    response = roles["other_user"].get(CHALLENGES_URL)

    ids = [c["id"] for c in response.data["results"]]
    assert ids.count(challenge.id) == 1
    assert response.data["count"] == len(ids)
    assert response.data["results"][0]["solves"] == 1


@pytest.mark.django_db
def test_flag_accepted_only_while_running(roles, organizer, started_event, finished_event, make_challenge):
    running = make_challenge(title="Running", author=organizer, is_private=True)
    past = make_challenge(title="Past", author=organizer, is_private=True)
    started_event.challenges.add(running)
    finished_event.challenges.add(past)

    accepted = roles["other_user"].post(submit_url(running.id), {"flag": "CTF{testtesttest}"}, format="json")
    rejected = roles["other_user"].post(submit_url(past.id), {"flag": "CTF{testtesttest}"}, format="json")

    assert accepted.status_code == 201
    assert accepted.data["correct"] is True
    assert rejected.status_code == 404
