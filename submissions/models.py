from django.conf import settings
from django.db import models

from challenges.models import Challenge


class Submission(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="submissions")
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, related_name="submissions")
    event = models.ForeignKey(
        "events.Event", on_delete=models.PROTECT, related_name="submissions", null=True, blank=True
    )
    is_correct = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "спроба"
        verbose_name_plural = "спроби"
        indexes = [
            models.Index(fields=["challenge", "is_correct", "created_at"], name="submission_solves_idx"),
            models.Index(fields=["user", "challenge"], name="submission_user_challenge_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "challenge"],
                condition=models.Q(is_correct=True, event__isnull=True),
                name="submission_one_solve_per_user",
            ),
            models.UniqueConstraint(
                fields=["user", "challenge", "event"],
                condition=models.Q(is_correct=True, event__isnull=False),
                name="submission_one_solve_per_user_in_event",
            ),
        ]

    def __str__(self):
        return f"{self.user} -> {self.challenge} ({'+' if self.is_correct else '-'})"
