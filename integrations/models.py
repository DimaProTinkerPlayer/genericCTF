from django.db import models


class Announcement(models.Model):
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="announcements")
    key = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["event", "key"], name="announcement_once_per_event"),
        ]

    def __str__(self):
        return f"{self.event} · {self.key}"
