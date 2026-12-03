from datetime import datetime, timedelta

import pytest
from django.contrib.auth import get_user_model

from submissions.models import Submission
from submissions.scoring import DECAY_SOLVES, challenge_points, first_blood_bonus

from .conftest import FLAG


def detail_url(pk):
    return f"/api/v1/challenges/{pk}/"


def make_users(count):
    return [get_user_model().objects.create_user(username=f"solver{number}", password="x") for number in range(count)]


def solve(user, challenge, is_correct=True):
    return Submission.objects.create(user=user, challenge=challenge, is_correct=is_correct)


@pytest.mark.parametrize("solves", [0, 1])
def test_points_start_at_initial(solves):
    assert challenge_points(500, solves) == 500


def test_points_decrease_with_solves():
    values = [challenge_points(500, solves) for solves in range(1, DECAY_SOLVES + 2)]

    assert values == sorted(values, reverse=True)
    assert len(set(values)) == len(values)


@pytest.mark.parametrize("solves", [DECAY_SOLVES + 1, DECAY_SOLVES + 2, 1000])
def test_points_stop_at_minimum(solves):
    assert challenge_points(500, solves) == 100


@pytest.mark.parametrize("initial", [1, 2, 3])
def test_minimum_never_below_one(initial):
    assert challenge_points(initial, 1000) >= 1


def test_points_are_integers():
    assert all(isinstance(challenge_points(333, solves), int) for solves in range(30))


def test_known_values():
    assert challenge_points(500, 11) == 400
    assert challenge_points(100, 21) == 20


def test_first_blood_bonus():
    assert first_blood_bonus(500) == 50
    assert first_blood_bonus(1) == 1


@pytest.mark.django_db
def test_no_solves(roles, challenge):
    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["solves"] == 0
    assert data["current_points"] == challenge.points
    assert data["first_blood"] is None


@pytest.mark.django_db
def test_solves_count_only_correct(roles, challenge):
    first, second, third = make_users(3)
    solve(first, challenge)
    solve(second, challenge)
    solve(third, challenge, is_correct=False)
    solve(third, challenge, is_correct=False)

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["solves"] == 2
    assert data["current_points"] == challenge_points(challenge.points, 2)


@pytest.mark.django_db
def test_first_blood_is_earliest_correct(roles, challenge):
    early_wrong, winner, late = make_users(3)
    solve(early_wrong, challenge, is_correct=False)
    first = solve(winner, challenge)
    solve(late, challenge)
    solve(early_wrong, challenge)

    data = roles["anon"].get(detail_url(challenge.id)).data["first_blood"]

    assert data["user"] == {"id": winner.id, "username": "solver1"}
    assert datetime.fromisoformat(data["solved_at"]) == first.created_at
    assert data["bonus"] == first_blood_bonus(challenge.points)


@pytest.mark.django_db
def test_first_blood_uses_time_not_id(roles, challenge):
    later, earlier = make_users(2)
    first = solve(later, challenge)
    second = solve(earlier, challenge)
    Submission.objects.filter(id=second.id).update(created_at=first.created_at - timedelta(minutes=5))

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["first_blood"]["user"]["username"] == "solver1"


@pytest.mark.django_db
def test_first_blood_tie_broken_by_id(roles, challenge):
    first_user, second_user = make_users(2)
    first = solve(first_user, challenge)
    second = solve(second_user, challenge)
    Submission.objects.filter(id=second.id).update(created_at=first.created_at)

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["first_blood"]["user"]["username"] == "solver0"


@pytest.mark.django_db
def test_points_not_stored(roles, challenge):
    for user in make_users(5):
        solve(user, challenge)

    data = roles["anon"].get(detail_url(challenge.id)).data
    challenge.refresh_from_db()

    assert challenge.points == 500
    assert data["points"] == 500
    assert data["current_points"] == challenge_points(500, 5) < 500


@pytest.mark.django_db
def test_list_has_scoring_fields(roles, make_challenge):
    solved = make_challenge()
    make_challenge()
    solve(make_users(1)[0], solved)

    results = roles["anon"].get("/api/v1/challenges/").data["results"]

    by_id = {item["id"]: item for item in results}
    assert by_id[solved.id]["solves"] == 1
    assert by_id[solved.id]["first_blood"]["user"]["username"] == "solver0"
    assert all({"solves", "current_points", "first_blood"} <= set(item) for item in results)


@pytest.mark.django_db
def test_solve_through_api_updates_scoring(roles, user, challenge):
    roles["user"].post(f"/api/v1/challenges/{challenge.id}/submissions/", {"flag": FLAG}, format="json")

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["solves"] == 1
    assert data["first_blood"]["user"]["id"] == user.id


@pytest.mark.django_db
def test_created_challenge_has_empty_scoring(roles, challenge):
    payload = {"title": "new", "description": "x", "category": challenge.category_id, "flag": "CTF{n}"}

    data = roles["user"].post("/api/v1/challenges/", payload, format="json").data

    assert data["solves"] == 0
    assert data["first_blood"] is None
    assert data["current_points"] == data["points"]


@pytest.mark.django_db
def test_list_query_count_with_solves(roles, make_challenge, django_assert_max_num_queries):
    users = make_users(5)
    for _ in range(10):
        item = make_challenge()
        for user in users:
            solve(user, item)

    with django_assert_max_num_queries(3):
        response = roles["anon"].get("/api/v1/challenges/")

    assert response.data["count"] == 10
    assert all(item["solves"] == 5 for item in response.data["results"])


@pytest.mark.django_db
def test_author_solve_not_counted(roles, make_challenge):
    author, solver = make_users(2)
    challenge = make_challenge(author=author)
    solve(author, challenge)
    solve(solver, challenge)

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["solves"] == 1
    assert data["first_blood"]["user"]["id"] == solver.id


@pytest.mark.django_db
def test_admin_solve_not_counted(roles, admin_user, make_challenge):
    author, solver = make_users(2)
    challenge = make_challenge(author=author)
    solve(admin_user, challenge)
    solve(solver, challenge)

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["solves"] == 1
    assert data["first_blood"]["user"]["id"] == solver.id


@pytest.mark.django_db
def test_only_excluded_solves(roles, admin_user, make_challenge):
    author = make_users(1)[0]
    challenge = make_challenge(author=author)
    solve(author, challenge)
    solve(admin_user, challenge)

    data = roles["anon"].get(detail_url(challenge.id)).data

    assert data["solves"] == 0
    assert data["first_blood"] is None
    assert data["current_points"] == challenge.points


@pytest.mark.django_db
def test_excluded_solves_still_saved(roles, admin_user, challenge):
    response = roles["admin"].post(f"/api/v1/challenges/{challenge.id}/submissions/", {"flag": FLAG}, format="json")

    assert response.data == {"correct": True}
    assert Submission.objects.filter(user=admin_user, is_correct=True).exists()
    assert roles["anon"].get(detail_url(challenge.id)).data["solves"] == 0
