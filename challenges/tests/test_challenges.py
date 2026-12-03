import logging

import pytest
from django.contrib.auth import get_user_model

from challenges.models import Category, Challenge

LIST_URL = "/api/v1/challenges/"


def detail_url(pk):
    return f"/api/v1/challenges/{pk}/"


@pytest.fixture
def web():
    return Category.objects.create(name="Web")


@pytest.fixture
def crypto():
    return Category.objects.create(name="Crypto")


@pytest.fixture
def stranger():
    return get_user_model().objects.create_user(username="stranger", password="S0me-strong-pass")


@pytest.fixture
def make_challenge(web):
    def make(author, title="task", status=Challenge.Status.ACTIVE, **extra):
        extra.setdefault("category", web)
        extra.setdefault("description", "опис")
        item = Challenge(title=title, author=author, status=status, **extra)
        item.set_flag("CTF{secret}")
        item.save()
        return item

    return make


@pytest.fixture
def catalog(make_challenge, user, stranger):
    return {
        "active": make_challenge(stranger, "active"),
        "private": make_challenge(stranger, "private", is_private=True),
        "stranger_draft": make_challenge(stranger, "stranger draft", Challenge.Status.DRAFT),
        "own_draft": make_challenge(user, "own draft", Challenge.Status.DRAFT),
        "own_rejected": make_challenge(user, "own rejected", Challenge.Status.REJECTED),
    }


def titles(response):
    return sorted(item["title"] for item in response.data["results"])


def payload(web_category, **extra):
    data = {
        "title": "XSS",
        "description": "Знайди XSS",
        "category": web_category.id,
        "difficulty": "medium",
        "points": 300,
        "flag": "CTF{xss}",
    }
    data.update(extra)
    return data


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, expected",
    [
        ("anon", ["active"]),
        ("user", ["active", "own draft", "own rejected"]),
        ("admin", ["active", "own draft", "own rejected", "private", "stranger draft"]),
    ],
)
def test_list_visibility(roles, catalog, role, expected):
    response = roles[role].get(LIST_URL)

    assert response.status_code == 200
    assert titles(response) == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, name, expected",
    [
        ("anon", "active", 200),
        ("anon", "own_draft", 404),
        ("anon", "private", 404),
        ("user", "own_draft", 200),
        ("user", "stranger_draft", 404),
        ("user", "private", 404),
        ("admin", "stranger_draft", 200),
        ("admin", "private", 200),
    ],
)
def test_detail_visibility(roles, catalog, role, name, expected):
    response = roles[role].get(detail_url(catalog[name].id))

    assert response.status_code == expected


@pytest.mark.django_db
def test_hidden_and_missing_look_the_same(roles, catalog):
    hidden = roles["user"].get(detail_url(catalog["stranger_draft"].id))
    missing = roles["user"].get(detail_url(999))

    assert hidden.status_code == missing.status_code == 404
    assert hidden.data == missing.data == {"error": "Задачу не знайдено.", "fields": {}}


@pytest.mark.django_db
def test_pagination_format(roles, make_challenge, stranger):
    for number in range(25):
        make_challenge(stranger, f"task {number:02}")

    first = roles["anon"].get(LIST_URL)
    second = roles["anon"].get(LIST_URL, {"page": 2})

    assert set(first.data) == {"count", "next", "previous", "results"}
    assert first.data["count"] == 25
    assert len(first.data["results"]) == 20
    assert first.data["previous"] is None
    assert "page=2" in first.data["next"]
    assert len(second.data["results"]) == 5
    assert second.data["next"] is None


@pytest.mark.django_db
def test_page_size_param(roles, make_challenge, stranger):
    for number in range(5):
        make_challenge(stranger, f"task {number}")

    response = roles["anon"].get(LIST_URL, {"page_size": 2})

    assert len(response.data["results"]) == 2


@pytest.mark.django_db
def test_page_out_of_range(roles, catalog):
    response = roles["anon"].get(LIST_URL, {"page": 50})

    assert response.status_code == 404


@pytest.mark.django_db
def test_filter_search(roles, make_challenge, stranger):
    make_challenge(stranger, "SQL injection")
    make_challenge(stranger, "Buffer overflow", description="Класичний sql")
    make_challenge(stranger, "RSA")

    response = roles["anon"].get(LIST_URL, {"search": "sql"})

    assert titles(response) == ["Buffer overflow", "SQL injection"]


@pytest.mark.django_db
def test_filter_category(roles, make_challenge, stranger, crypto):
    make_challenge(stranger, "web task")
    make_challenge(stranger, "crypto task", category=crypto)

    response = roles["anon"].get(LIST_URL, {"category": crypto.id})

    assert titles(response) == ["crypto task"]


@pytest.mark.django_db
def test_filter_difficulty(roles, make_challenge, stranger):
    make_challenge(stranger, "easy one")
    make_challenge(stranger, "hard one", difficulty=Challenge.Difficulty.HARD)

    response = roles["anon"].get(LIST_URL, {"difficulty": "hard"})

    assert titles(response) == ["hard one"]


@pytest.mark.django_db
def test_filter_author(roles, make_challenge, user, stranger):
    make_challenge(user, "mine")
    make_challenge(stranger, "not mine")

    response = roles["anon"].get(LIST_URL, {"author": user.id})

    assert titles(response) == ["mine"]


@pytest.mark.django_db
def test_filter_status_respects_visibility(roles, catalog):
    user_response = roles["user"].get(LIST_URL, {"status": "draft"})
    admin_response = roles["admin"].get(LIST_URL, {"status": "draft"})

    assert titles(user_response) == ["own draft"]
    assert titles(admin_response) == ["own draft", "stranger draft"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ordering, expected",
    [
        ("points", ["cheap", "mid", "expensive"]),
        ("-points", ["expensive", "mid", "cheap"]),
        ("title", ["cheap", "expensive", "mid"]),
        ("-created_at", ["expensive", "cheap", "mid"]),
    ],
)
def test_ordering(roles, make_challenge, stranger, ordering, expected):
    make_challenge(stranger, "mid", points=200)
    make_challenge(stranger, "cheap", points=100)
    make_challenge(stranger, "expensive", points=500)

    response = roles["anon"].get(LIST_URL, {"ordering": ordering})

    assert [item["title"] for item in response.data["results"]] == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params, field",
    [
        ({"difficulty": "insane"}, "difficulty"),
        ({"status": "deleted"}, "status"),
        ({"category": "web"}, "category"),
        ({"author": "-1"}, "author"),
        ({"ordering": "flag"}, "ordering"),
        ({"colour": "red"}, "colour"),
    ],
)
def test_invalid_filter(roles, params, field):
    response = roles["anon"].get(LIST_URL, params)

    assert response.status_code == 400
    assert field in response.data["fields"]


@pytest.mark.django_db
def test_flag_never_returned(roles, catalog, web):
    responses = [
        roles["admin"].get(LIST_URL).data["results"][0],
        roles["admin"].get(detail_url(catalog["active"].id)).data,
        roles["user"].post(LIST_URL, payload(web), format="json").data,
        roles["admin"].patch(detail_url(catalog["active"].id), {"flag": "CTF{new}"}, format="json").data,
    ]

    for data in responses:
        assert "flag" not in data
        assert "CTF{" not in str(data)


@pytest.mark.django_db
def test_create_requires_auth(roles, web):
    response = roles["anon"].post(LIST_URL, payload(web), format="json")

    assert response.status_code == 401
    assert not Challenge.objects.exists()


@pytest.mark.django_db
def test_create_sets_author_and_draft(roles, user, stranger, web):
    data = payload(web, status="active", author=stranger.id, is_private=True)

    response = roles["user"].post(LIST_URL, data, format="json")

    assert response.status_code == 201
    challenge = Challenge.objects.get(id=response.data["id"])
    assert challenge.author == user
    assert challenge.status == Challenge.Status.DRAFT
    assert challenge.is_private is True
    assert challenge.check_flag("CTF{xss}")
    assert response.data["author"] == {"id": user.id, "username": user.username}
    assert response.data["category_name"] == "Web"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field, value",
    [
        ("title", ""),
        ("flag", "   "),
        ("category", 999),
        ("difficulty", "insane"),
        ("points", 0),
    ],
)
def test_create_invalid(roles, web, field, value):
    response = roles["user"].post(LIST_URL, payload(web, **{field: value}), format="json")

    assert response.status_code == 400
    assert field in response.data["fields"]


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["title", "description", "category", "flag"])
def test_create_required_fields(roles, web, field):
    data = payload(web)
    del data[field]

    response = roles["user"].post(LIST_URL, data, format="json")

    assert response.status_code == 400
    assert field in response.data["fields"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, name, expected",
    [
        ("anon", "active", 401),
        ("user", "active", 403),
        ("user", "own_draft", 200),
        ("user", "stranger_draft", 404),
        ("admin", "stranger_draft", 200),
    ],
)
def test_update_permissions(roles, catalog, role, name, expected):
    challenge = catalog[name]

    response = roles[role].patch(detail_url(challenge.id), {"title": "renamed"}, format="json")

    assert response.status_code == expected
    challenge.refresh_from_db()
    assert (challenge.title == "renamed") == (expected == 200)


@pytest.mark.django_db
def test_forbidden_message(roles, catalog):
    response = roles["user"].patch(detail_url(catalog["active"].id), {"title": "x"}, format="json")

    assert response.data["error"] == "Змінювати може лише автор або адміністратор."


@pytest.mark.django_db
def test_update_cannot_change_status_or_author(roles, catalog, stranger):
    challenge = catalog["own_draft"]

    response = roles["user"].patch(detail_url(challenge.id), {"status": "active", "author": stranger.id}, format="json")

    assert response.status_code == 200
    challenge.refresh_from_db()
    assert challenge.status == Challenge.Status.DRAFT
    assert challenge.author.username == "player"


@pytest.mark.django_db
def test_update_flag(roles, catalog):
    challenge = catalog["own_draft"]

    roles["user"].patch(detail_url(challenge.id), {"flag": "CTF{changed}"}, format="json")

    challenge.refresh_from_db()
    assert challenge.check_flag("CTF{changed}")
    assert not challenge.check_flag("CTF{secret}")


@pytest.mark.django_db
def test_update_without_flag_keeps_it(roles, catalog):
    challenge = catalog["own_draft"]

    roles["user"].patch(detail_url(challenge.id), {"points": 50}, format="json")

    challenge.refresh_from_db()
    assert challenge.check_flag("CTF{secret}")
    assert challenge.points == 50


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, name, expected",
    [
        ("anon", "active", 401),
        ("user", "active", 403),
        ("user", "stranger_draft", 404),
        ("user", "own_draft", 204),
        ("admin", "active", 204),
    ],
)
def test_delete_permissions(roles, catalog, role, name, expected):
    challenge = catalog[name]

    response = roles[role].delete(detail_url(challenge.id))

    assert response.status_code == expected
    assert Challenge.objects.filter(id=challenge.id).exists() == (expected != 204)


@pytest.mark.django_db
def test_list_query_count_does_not_grow(roles, make_challenge, stranger, django_assert_max_num_queries):
    for number in range(15):
        author = get_user_model().objects.create_user(username=f"author{number}", password="x")
        make_challenge(author, f"task {number}")

    with django_assert_max_num_queries(3):
        response = roles["anon"].get(LIST_URL)

    assert response.data["count"] == 15


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params, field",
    [
        ({"page": "abc"}, "page"),
        ({"page": "0"}, "page"),
        ({"page_size": "0"}, "page_size"),
        ({"page_size": "101"}, "page_size"),
    ],
)
def test_invalid_pagination_params(roles, params, field):
    response = roles["anon"].get(LIST_URL, params)

    assert response.status_code == 400
    assert field in response.data["fields"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role, name, method, expected",
    [
        ("user", "active", "patch", 403),
        ("user", "stranger_draft", "get", 404),
        ("anon", "active", "delete", 401),
    ],
)
def test_rejected_requests_logged_as_warning(roles, catalog, caplog, role, name, method, expected):
    with caplog.at_level(logging.WARNING, logger="api"):
        response = getattr(roles[role], method)(detail_url(catalog[name].id), {}, format="json")

    assert response.status_code == expected
    [record] = [item for item in caplog.records if item.name == "api"]
    assert record.levelno == logging.WARNING
    assert f"rejected with {expected}" in record.getMessage()


@pytest.mark.django_db
def test_successful_requests_not_logged_as_warning(roles, catalog, caplog):
    with caplog.at_level(logging.WARNING, logger="api"):
        roles["anon"].get(LIST_URL)

    assert not [item for item in caplog.records if item.name == "api"]


@pytest.mark.django_db
def test_create_public_by_default(roles, web):
    response = roles["user"].post(LIST_URL, payload(web), format="json")

    assert response.data["is_private"] is False


@pytest.mark.django_db
def test_own_private_visible_only_to_author_and_admin(roles, user, web):
    response = roles["user"].post(LIST_URL, payload(web, is_private=True), format="json")
    challenge_id = response.data["id"]
    Challenge.objects.filter(id=challenge_id).update(status=Challenge.Status.ACTIVE)

    assert roles["user"].get(detail_url(challenge_id)).status_code == 200
    assert roles["admin"].get(detail_url(challenge_id)).status_code == 200
    assert roles["anon"].get(detail_url(challenge_id)).status_code == 404


@pytest.mark.django_db
def test_update_is_private(roles, catalog):
    challenge = catalog["own_draft"]

    response = roles["user"].patch(detail_url(challenge.id), {"is_private": True}, format="json")

    assert response.status_code == 200
    challenge.refresh_from_db()
    assert challenge.is_private is True


@pytest.mark.django_db
@pytest.mark.parametrize("fmt", ["json", "api"])
def test_format_param_allowed(roles, catalog, fmt):
    response = roles["anon"].get(LIST_URL, {"format": fmt})

    assert response.status_code == 200
