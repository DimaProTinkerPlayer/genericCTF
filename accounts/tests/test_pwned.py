import hashlib
import logging

import pytest
import requests
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.validators import PwnedPasswordValidator

PASSWORD = "StrongPass123"
SHA1 = hashlib.sha1(PASSWORD.encode("utf-8")).hexdigest().upper()


def test_sends_only_prefix_with_timeout(no_pwned_requests):
    PwnedPasswordValidator().validate(PASSWORD)

    no_pwned_requests.assert_called_once_with("https://api.pwnedpasswords.com/range/" + SHA1[:5], timeout=3)
    assert PASSWORD not in str(no_pwned_requests.call_args)
    assert SHA1[5:] not in str(no_pwned_requests.call_args)


def test_pwned_password_rejected(no_pwned_requests):
    no_pwned_requests.return_value.text = f"0018A45C4D1DEF81644B54AB7F969B88D65:1\r\n{SHA1[5:]}:42"

    with pytest.raises(ValidationError) as error:
        PwnedPasswordValidator().validate(PASSWORD)

    assert error.value.messages == ["Цей пароль є у відомих витоках даних. Оберіть інший пароль."]


def test_safe_password_accepted(no_pwned_requests):
    no_pwned_requests.return_value.text = "0018A45C4D1DEF81644B54AB7F969B88D65:1"

    PwnedPasswordValidator().validate(PASSWORD)


@pytest.mark.parametrize("error", [requests.Timeout(), requests.ConnectionError(), requests.HTTPError()])
def test_service_unavailable_does_not_block(no_pwned_requests, caplog, error):
    no_pwned_requests.side_effect = error

    with caplog.at_level(logging.WARNING):
        PwnedPasswordValidator().validate(PASSWORD)

    assert "Have I Been Pwned is unavailable" in caplog.text
    assert PASSWORD not in caplog.text


def test_help_text():
    assert PwnedPasswordValidator().get_help_text() == "Пароль не повинен бути у відомих витоках даних."


@pytest.mark.django_db
def test_register_with_pwned_password_returns_400(no_pwned_requests):
    no_pwned_requests.return_value.text = f"{SHA1[5:]}:42"
    data = {"username": "player1", "email": "player1@example.com", "password": PASSWORD, "password_confirm": PASSWORD}

    response = APIClient().post(reverse("accounts:register"), data, format="json")

    assert response.status_code == 400
    assert response.data["fields"]["password"] == ["Цей пароль є у відомих витоках даних. Оберіть інший пароль."]
