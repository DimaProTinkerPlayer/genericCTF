import logging

import pytest
from django.contrib.auth import get_user_model

from challenges.models import Category, Challenge

Status = Challenge.Status


def status_url(pk):
    return f"/api/v1/challenges/{pk}/status/"


def detail_url(pk):
    return f"/api/v1/challenges/{pk}/"


@pytest.fixture
def make_challenge(user):
    category = Category.objects.create(name="Web")

    def make(status, author=None):
        item = Challenge(title="task", description="x", category=category, author=author or user, status=status)
        item.set_flag("CTF{x}")
        item.save()
        return item

    return make


def change(client, challenge, new_status):
    return client.patch(status_url(challenge.id), {"status": new_status}, format="json")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, old, new",
    [
        ("user", Status.DRAFT, Status.REVIEW),
        ("user", Status.REJECTED, Status.REVIEW),
        ("admin", Status.DRAFT, Status.REVIEW),
        ("admin", Status.REVIEW, Status.ACTIVE),
        ("admin", Status.REVIEW, Status.REJECTED),
        ("admin", Status.REJECTED, Status.REVIEW),
    ],
)
def test_allowed_transitions(roles, make_challenge, role, old, new):
    challenge = make_challenge(old)

    response = change(roles[role], challenge, new)

    assert response.status_code == 200
    assert response.data["status"] == new
    challenge.refresh_from_db()
    assert challenge.status == new


@pytest.mark.django_db
@pytest.mark.parametrize(
    "old, new",
    [
        (Status.REVIEW, Status.ACTIVE),
        (Status.REVIEW, Status.REJECTED),
        (Status.DRAFT, Status.ACTIVE),
        (Status.REJECTED, Status.ACTIVE),
    ],
)
def test_author_cannot_publish_or_reject(roles, make_challenge, old, new):
    challenge = make_challenge(old)

    response = change(roles["user"], challenge, new)

    assert response.status_code == 403
    assert response.data["error"] == "Опублікувати або відхилити задачу може лише адміністратор."
    challenge.refresh_from_db()
    assert challenge.status == old


@pytest.mark.django_db
@pytest.mark.parametrize(
    "old, new",
    [
        (Status.DRAFT, Status.ACTIVE),
        (Status.DRAFT, Status.REJECTED),
        (Status.DRAFT, Status.DRAFT),
        (Status.REVIEW, Status.DRAFT),
        (Status.REVIEW, Status.REVIEW),
        (Status.ACTIVE, Status.REVIEW),
        (Status.ACTIVE, Status.DRAFT),
        (Status.ACTIVE, Status.REJECTED),
        (Status.REJECTED, Status.DRAFT),
        (Status.REJECTED, Status.REJECTED),
    ],
)
def test_forbidden_transitions(roles, make_challenge, old, new):
    challenge = make_challenge(old)

    response = change(roles["admin"], challenge, new)

    assert response.status_code == 409
    challenge.refresh_from_db()
    assert challenge.status == old


@pytest.mark.django_db
def test_conflict_message(roles, make_challenge):
    challenge = make_challenge(Status.ACTIVE)

    response = change(roles["admin"], challenge, Status.DRAFT)

    assert response.data == {"error": "Неможливо змінити статус з «Опублікована» на «Чернетка».", "fields": {}}


@pytest.mark.django_db
@pytest.mark.parametrize("data", [{"status": "deleted"}, {"status": ""}, {}])
def test_unknown_status(roles, make_challenge, data):
    challenge = make_challenge(Status.DRAFT)

    response = roles["user"].patch(status_url(challenge.id), data, format="json")

    assert response.status_code == 400
    assert "status" in response.data["fields"]


@pytest.mark.django_db
def test_requires_auth(roles, make_challenge):
    challenge = make_challenge(Status.DRAFT)

    assert change(roles["anon"], challenge, Status.REVIEW).status_code == 401


@pytest.mark.django_db
def test_stranger_cannot_change_visible_challenge(roles, make_challenge, admin_user):
    challenge = make_challenge(Status.ACTIVE, author=admin_user)

    response = change(roles["user"], challenge, Status.REVIEW)

    assert response.status_code == 403


@pytest.mark.django_db
def test_hidden_challenge_not_found(roles, make_challenge):
    stranger = get_user_model().objects.create_user(username="stranger", password="x")
    challenge = make_challenge(Status.DRAFT, author=stranger)

    assert change(roles["user"], challenge, Status.REVIEW).status_code == 404
    assert roles["user"].patch(status_url(999), {"status": "review"}, format="json").status_code == 404


@pytest.mark.django_db
def test_full_lifecycle(roles, make_challenge):
    challenge = make_challenge(Status.DRAFT)

    assert change(roles["user"], challenge, Status.REVIEW).status_code == 200
    assert change(roles["admin"], challenge, Status.REJECTED).status_code == 200
    assert change(roles["user"], challenge, Status.REVIEW).status_code == 200
    assert change(roles["admin"], challenge, Status.ACTIVE).status_code == 200
    assert roles["anon"].get(detail_url(challenge.id)).status_code == 200


@pytest.mark.django_db
def test_status_change_logged(roles, user, make_challenge, caplog):
    challenge = make_challenge(Status.DRAFT)

    with caplog.at_level(logging.INFO, logger="challenges.views"):
        change(roles["user"], challenge, Status.REVIEW)

    assert f"Challenge {challenge.id} status draft -> review by user {user.id}" in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize("old", [Status.DRAFT, Status.REJECTED])
def test_author_edits_draft_and_rejected(roles, make_challenge, old):
    challenge = make_challenge(old)

    response = roles["user"].patch(detail_url(challenge.id), {"title": "renamed"}, format="json")

    assert response.status_code == 200
    challenge.refresh_from_db()
    assert challenge.title == "renamed"


@pytest.mark.django_db
@pytest.mark.parametrize("old", [Status.REVIEW, Status.ACTIVE])
def test_author_cannot_edit_review_or_active(roles, make_challenge, old):
    challenge = make_challenge(old)

    response = roles["user"].patch(detail_url(challenge.id), {"title": "renamed"}, format="json")

    assert response.status_code == 409
    assert response.data["error"] == "Редагувати можна лише чернетку або відхилену задачу."
    challenge.refresh_from_db()
    assert challenge.title == "task"


@pytest.mark.django_db
@pytest.mark.parametrize("old", [Status.REVIEW, Status.ACTIVE])
def test_admin_edits_any_status(roles, make_challenge, old):
    challenge = make_challenge(old)

    response = roles["admin"].patch(detail_url(challenge.id), {"title": "renamed"}, format="json")

    assert response.status_code == 200


@pytest.mark.django_db
def test_edit_cannot_change_status(roles, make_challenge):
    challenge = make_challenge(Status.DRAFT)

    roles["user"].patch(detail_url(challenge.id), {"status": "active"}, format="json")

    challenge.refresh_from_db()
    assert challenge.status == Status.DRAFT


@pytest.mark.django_db
@pytest.mark.parametrize("old", [Status.DRAFT, Status.REJECTED])
def test_author_deletes_draft_and_rejected(roles, make_challenge, old):
    challenge = make_challenge(old)

    response = roles["user"].delete(detail_url(challenge.id))

    assert response.status_code == 204
    assert not Challenge.objects.filter(id=challenge.id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("old", [Status.REVIEW, Status.ACTIVE])
def test_author_cannot_delete_review_or_active(roles, make_challenge, old):
    challenge = make_challenge(old)

    response = roles["user"].delete(detail_url(challenge.id))

    assert response.status_code == 403
    assert response.data["error"] == "Видалити задачу на модерації або опубліковану може лише адміністратор."
    assert Challenge.objects.filter(id=challenge.id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("old", [Status.REVIEW, Status.ACTIVE])
def test_admin_deletes_any_status(roles, make_challenge, old):
    challenge = make_challenge(old)

    assert roles["admin"].delete(detail_url(challenge.id)).status_code == 204
