from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class User(AbstractUser):
    class Role(models.TextChoices):
        USER = "user", "Користувач"
        ORGANIZER = "organizer", "Організатор"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)

    class Meta(AbstractUser.Meta):
        constraints = [
            models.UniqueConstraint(Lower("username"), name="unique_username_ignore_case"),
            models.UniqueConstraint(Lower("email"), condition=~models.Q(email=""), name="unique_email_ignore_case"),
        ]

    def __str__(self):
        return self.username
