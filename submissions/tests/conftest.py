import pytest
from django.core.cache import cache

from challenges.models import Category, Challenge
from challenges.tests.conftest import admin_user, auth_client, roles, user  # noqa: F401

FLAG = "CTF{right}"


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def make_challenge(admin_user):  # noqa: F811
    category = Category.objects.create(name="Web")

    def make(status=Challenge.Status.ACTIVE, author=None, **extra):
        item = Challenge(
            title="task",
            description="x",
            category=category,
            author=author or admin_user,
            status=status,
            **extra,
        )
        item.set_flag(FLAG)
        item.save()
        return item

    return make


@pytest.fixture
def challenge(make_challenge):
    return make_challenge()
