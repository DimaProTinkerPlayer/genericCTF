from datetime import timedelta

import pytest
from django.urls import reverse

from scoreboard.pagination import ScoreboardPagination
from submissions.scoring import FIRST_BLOOD_BONUS

URL = reverse("scoreboard:scoreboard")


def ranking(response):
    return [(row["user"]["username"], row["score"]) for row in response.data["results"]]


@pytest.mark.django_db
def test_empty_scoreboard_is_public(api_client):
    response = api_client.get(URL)

    assert response.status_code == 200
    assert response.data["count"] == 0
    assert response.data["results"] == []


@pytest.mark.django_db
def test_points_and_first_blood(api_client, make_user, make_challenge, solve, now):
    dima, yura = make_user("dima"), make_user("yura")
    easy, hard = make_challenge("Easy", points=100), make_challenge("Hard", points=200)
    solve(dima, easy, now - timedelta(hours=3))
    solve(yura, easy, now - timedelta(hours=2))
    solve(yura, hard, now - timedelta(hours=1))

    response = api_client.get(URL)

    assert ranking(response) == [("yura", 300 + FIRST_BLOOD_BONUS), ("dima", 100 + FIRST_BLOOD_BONUS)]
    yura_row = response.data["results"][0]
    assert yura_row["place"] == 1
    assert yura_row["solved"] == 2
    assert yura_row["first_bloods"] == 1


@pytest.mark.django_db
def test_wrong_flags_not_counted(api_client, make_user, make_challenge, solve, now):
    dima = make_user("dima")
    solve(dima, make_challenge(), now, is_correct=False)

    response = api_client.get(URL)

    assert response.data["results"] == []


@pytest.mark.django_db
def test_admin_and_author_excluded(api_client, make_user, author, make_challenge, solve, now):
    admin, dima = make_user("admin", is_staff=True), make_user("dima")
    challenge = make_challenge()
    solve(admin, challenge, now - timedelta(hours=3))
    solve(author, challenge, now - timedelta(hours=2))
    solve(dima, challenge, now - timedelta(hours=1))

    response = api_client.get(URL)

    assert ranking(response) == [("dima", 100 + FIRST_BLOOD_BONUS)]


@pytest.mark.django_db
def test_tie_goes_to_who_reached_score_first(api_client, make_user, make_challenge, solve, now):
    dima, yura = make_user("dima"), make_user("yura")
    solve(yura, make_challenge("First"), now - timedelta(hours=1))
    solve(dima, make_challenge("Second"), now - timedelta(hours=2))

    response = api_client.get(URL)

    assert ranking(response) == [("dima", 150), ("yura", 150)]


@pytest.mark.django_db
def test_pagination_keeps_places(api_client, make_user, make_challenge, solve, now, monkeypatch):
    monkeypatch.setattr(ScoreboardPagination, "page_size", 1)
    challenge = make_challenge()
    solve(make_user("dima"), challenge, now - timedelta(hours=2))
    solve(make_user("yura"), challenge, now - timedelta(hours=1))

    response = api_client.get(URL, {"page": 2})

    assert response.data["count"] == 2
    assert response.data["results"][0]["place"] == 2
    assert response.data["results"][0]["user"]["username"] == "yura"


@pytest.mark.django_db
def test_event_counts_only_event_challenges_in_time(api_client, make_user, make_challenge, solve, running_event):
    dima, yura, vova, vanya = (make_user(name) for name in ("dima", "yura", "vova", "vanya"))
    in_event, practice = make_challenge("In event"), make_challenge("Practice only")
    running_event.challenges.add(in_event)
    solve(dima, in_event, running_event.start + timedelta(minutes=10), event=running_event)
    solve(yura, in_event, running_event.start - timedelta(minutes=10))
    solve(vova, in_event, running_event.end + timedelta(minutes=10))
    solve(vanya, practice, running_event.start + timedelta(minutes=10))

    response = api_client.get(URL, {"event": running_event.id})

    assert ranking(response) == [("dima", 100 + FIRST_BLOOD_BONUS)]


@pytest.mark.django_db
def test_event_first_blood_counts_inside_event(api_client, make_user, make_challenge, solve, running_event):
    dima, yura = make_user("dima"), make_user("yura")
    challenge = make_challenge()
    running_event.challenges.add(challenge)
    solve(dima, challenge, running_event.start - timedelta(days=1))
    solve(yura, challenge, running_event.start + timedelta(minutes=5), event=running_event)

    event_response = api_client.get(URL, {"event": running_event.id})
    global_response = api_client.get(URL)

    assert ranking(event_response) == [("yura", 100 + FIRST_BLOOD_BONUS)]
    assert ranking(global_response) == [("dima", 100 + FIRST_BLOOD_BONUS)]


@pytest.mark.django_db
def test_event_organizer_excluded(api_client, make_user, make_challenge, solve, running_event):
    challenge = make_challenge()
    running_event.challenges.add(challenge)
    solve(running_event.organizer, challenge, running_event.start + timedelta(minutes=5), event=running_event)

    response = api_client.get(URL, {"event": running_event.id})

    assert response.data["results"] == []


@pytest.mark.django_db
def test_event_not_found(api_client):
    response = api_client.get(URL, {"event": 6767})

    assert response.status_code == 404


@pytest.mark.parametrize("params", [{"event": "ear78ggffufg"}, {"event": 0}, {"sort": "score"}])
@pytest.mark.django_db
def test_invalid_params(api_client, params):
    response = api_client.get(URL, params)

    assert response.status_code == 400


@pytest.mark.django_db
def test_global_ignores_solves_during_event(api_client, make_user, make_challenge, solve, running_event):
    dima, yura = make_user("dima"), make_user("yura")
    challenge = make_challenge()
    running_event.challenges.add(challenge)
    solve(yura, challenge, running_event.start + timedelta(minutes=5), event=running_event)
    solve(dima, challenge, running_event.end + timedelta(minutes=5))

    response = api_client.get(URL)

    assert ranking(response) == [("dima", 100 + FIRST_BLOOD_BONUS)]


@pytest.mark.django_db
def test_global_keeps_challenge_solves_outside_event(api_client, make_user, make_challenge, solve, running_event):
    dima = make_user("dima")
    in_event, practice = make_challenge("In event"), make_challenge("Practice")
    running_event.challenges.add(in_event)
    solve(dima, practice, running_event.start + timedelta(minutes=5))

    response = api_client.get(URL)

    assert ranking(response) == [("dima", 100 + FIRST_BLOOD_BONUS)]


@pytest.mark.django_db
def test_page_size(api_client, make_user, make_challenge, solve, now):
    challenge = make_challenge()
    for name in ("dima", "yura", "jorjio"):
        solve(make_user(name), challenge, now - timedelta(hours=1))

    response = api_client.get(URL, {"page_size": 2})

    assert response.data["count"] == 3
    assert len(response.data["results"]) == 2


@pytest.mark.parametrize("page_size", [0, 101, "abc"])
@pytest.mark.django_db
def test_invalid_page_size(api_client, page_size):
    response = api_client.get(URL, {"page_size": page_size})

    assert response.status_code == 400


@pytest.mark.django_db
def test_places_with_page_size(api_client, make_user, make_challenge, solve, now):
    challenge = make_challenge()
    for hours, name in enumerate(("dima", "yura", "opsecdemon")):
        solve(make_user(name), challenge, now - timedelta(hours=3 - hours))

    response = api_client.get(URL, {"page_size": 2, "page": 2})

    assert [(row["place"], row["user"]["username"]) for row in response.data["results"]] == [(3, "opsecdemon")]
