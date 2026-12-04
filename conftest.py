from unittest import mock

import pytest


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def no_pwned_requests():
    response = mock.Mock(text="")
    with mock.patch("accounts.validators.requests.get", return_value=response) as get:
        yield get
