import hashlib
import logging

import requests
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)


class PasswordComplexityValidator:
    message = "Пароль має містити хоча б одну літеру і одну цифру."

    def validate(self, password, user=None):
        has_letter = any(char.isalpha() for char in password)
        has_digit = any(char.isdigit() for char in password)
        if not has_letter or not has_digit:
            raise ValidationError(self.message, code="password_too_simple")

    def get_help_text(self):
        return self.message


class PwnedPasswordValidator:
    url = "https://api.pwnedpasswords.com/range/"
    timeout = 3
    message = "Цей пароль є у відомих витоках даних. Оберіть інший пароль."

    def validate(self, password, user=None):
        sha1 = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
        prefix = sha1[:5]
        suffix = sha1[5:]

        try:
            response = requests.get(self.url + prefix, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as error:
            logger.warning("Have I Been Pwned is unavailable: %s", type(error).__name__)
            return

        for line in response.text.splitlines():
            found_suffix = line.split(":")[0]
            if found_suffix == suffix:
                raise ValidationError(self.message, code="password_pwned")

    def get_help_text(self):
        return "Пароль не повинен бути у відомих витоках даних."
