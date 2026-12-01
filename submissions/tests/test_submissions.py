import logging

import pytest
from django.db import IntegrityError
from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle

from challenges.models import Challenge
from submissions.models import Submission

from .conftest import FLAG


def url(pk):
    return f"/api/v1/challenges/{pk}/submissions/"


def submit(client, challenge, flag):
    return client.post(url(challenge.id), {"flag": flag}, format="json")


@pytest.mark.django_db
def test_correct_flag(roles, user, challenge):
    response = submit(roles["user"], challenge, FLAG)

    assert response.status_code == 201
    assert response.data == {"correct": True}
    assert Submission.objects.get().is_correct is True


@pytest.mark.django_db
def test_correct_flag_with_spaces(roles, challenge):
    response = submit(roles["user"], challenge, f"  {FLAG}\n")

    assert response.data == {"correct": True}


@pytest.mark.django_db
def test_wrong_flag_is_saved(roles, user, challenge):
    response = submit(roles["user"], challenge, "CTF{wrong}")

    assert response.status_code == 201
    assert response.data == {"correct": False}
    submission = Submission.objects.get()
    assert submission.user == user
    assert submission.challenge == challenge
    assert submission.is_correct is False


@pytest.mark.django_db
def test_every_attempt_is_saved(roles, challenge):
    for flag in ["a", "b", FLAG]:
        submit(roles["user"], challenge, flag)

    assert Submission.objects.count() == 3


@pytest.mark.django_db
def test_already_solved(roles, challenge):
    submit(roles["user"], challenge, FLAG)

    response = submit(roles["user"], challenge, FLAG)

    assert response.status_code == 409
    assert response.data["error"] == "Задачу вже розв'язано."
    assert Submission.objects.count() == 1


@pytest.mark.django_db
def test_already_solved_race(roles, user, challenge, monkeypatch):
    Submission.objects.create(user=user, challenge=challenge, is_correct=True)
    monkeypatch.setattr("django.db.models.query.QuerySet.exists", lambda self: False)

    response = submit(roles["user"], challenge, FLAG)

    assert response.status_code == 409
    assert Submission.objects.count() == 1


@pytest.mark.django_db
def test_other_user_can_still_solve(roles, admin_user, challenge):
    submit(roles["admin"], challenge, FLAG)

    response = submit(roles["user"], challenge, FLAG)

    assert response.status_code == 201
    assert response.data == {"correct": True}


@pytest.mark.django_db
def test_requires_auth(roles, challenge):
    assert submit(roles["anon"], challenge, FLAG).status_code == 401
    assert roles["anon"].get(url(challenge.id)).status_code == 401
    assert not Submission.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("data", [{}, {"flag": ""}, {"flag": "a" * 256}])
def test_invalid_payload(roles, challenge, data):
    response = roles["user"].post(url(challenge.id), data, format="json")

    assert response.status_code == 400
    assert "flag" in response.data["fields"]
    assert not Submission.objects.exists()


@pytest.mark.django_db
def test_missing_challenge(roles):
    response = roles["user"].post(url(999), {"flag": FLAG}, format="json")

    assert response.status_code == 404
    assert response.data["error"] == "Задачу не знайдено."


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["draft", "review", "rejected"])
def test_not_active_challenge(roles, make_challenge, status):
    challenge = make_challenge(status=status)

    response = submit(roles["user"], challenge, FLAG)

    assert response.status_code == 404
    assert not Submission.objects.exists()


@pytest.mark.django_db
def test_own_draft_not_accepted(roles, user, make_challenge):
    challenge = make_challenge(status=Challenge.Status.DRAFT, author=user)

    assert submit(roles["user"], challenge, FLAG).status_code == 404


@pytest.mark.django_db
def test_private_challenge_hidden(roles, make_challenge):
    challenge = make_challenge(is_private=True)

    assert submit(roles["user"], challenge, FLAG).status_code == 404


@pytest.mark.django_db
def test_list_own_submissions(roles, admin_user, challenge):
    submit(roles["user"], challenge, "first")
    submit(roles["user"], challenge, FLAG)
    submit(roles["admin"], challenge, "admin attempt")

    response = roles["user"].get(url(challenge.id))

    assert response.status_code == 200
    assert [item["is_correct"] for item in response.data] == [True, False]
    assert set(response.data[0]) == {"id", "is_correct", "created_at"}


@pytest.mark.django_db
def test_list_hidden_challenge(roles, make_challenge):
    challenge = make_challenge(status=Challenge.Status.DRAFT)

    assert roles["user"].get(url(challenge.id)).status_code == 404


@pytest.mark.django_db
def test_flag_not_in_logs(roles, challenge, caplog):
    with caplog.at_level(logging.DEBUG):
        submit(roles["user"], challenge, FLAG)
        submit(roles["admin"], challenge, "CTF{wrong-guess}")

    assert caplog.records
    assert FLAG not in caplog.text
    assert "wrong-guess" not in caplog.text


@pytest.mark.django_db
def test_throttling(roles, challenge, monkeypatch):
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**api_settings.DEFAULT_THROTTLE_RATES, "submissions": "3/min"}
    )

    codes = [submit(roles["user"], challenge, "wrong").status_code for _ in range(4)]

    assert codes == [201, 201, 201, 429]
    assert Submission.objects.count() == 3
    response = submit(roles["user"], challenge, "wrong")
    assert response.data["error"].startswith("Забагато спроб. Спробуйте пізніше.")


@pytest.mark.django_db
def test_throttling_is_per_user(roles, challenge, monkeypatch):
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**api_settings.DEFAULT_THROTTLE_RATES, "submissions": "1/min"}
    )

    assert submit(roles["user"], challenge, "wrong").status_code == 201
    assert submit(roles["admin"], challenge, "wrong").status_code == 201
    assert submit(roles["user"], challenge, "wrong").status_code == 429


@pytest.mark.django_db
def test_get_not_throttled(roles, challenge, monkeypatch):
    monkeypatch.setattr(
        ScopedRateThrottle, "THROTTLE_RATES", {**api_settings.DEFAULT_THROTTLE_RATES, "submissions": "1/min"}
    )

    codes = [roles["user"].get(url(challenge.id)).status_code for _ in range(3)]

    assert codes == [200, 200, 200]


@pytest.mark.django_db
def test_one_correct_submission_per_user_in_database(user, challenge):
    Submission.objects.create(user=user, challenge=challenge, is_correct=True)
    Submission.objects.create(user=user, challenge=challenge, is_correct=False)

    with pytest.raises(IntegrityError):
        Submission.objects.create(user=user, challenge=challenge, is_correct=True)


@pytest.mark.django_db
def test_str(user, challenge):
    submission = Submission.objects.create(user=user, challenge=challenge, is_correct=True)

    assert str(submission) == "player -> task (+)"


@pytest.mark.django_db
def test_admin_changelist(client, admin_user, user, challenge):
    admin_user.is_superuser = True
    admin_user.save()
    Submission.objects.create(user=user, challenge=challenge, is_correct=False)
    client.force_login(admin_user)

    assert client.get("/admin/submissions/submission/").status_code == 200
