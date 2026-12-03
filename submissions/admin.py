from django.contrib import admin

from .models import Submission


class SubmissionAdmin(admin.ModelAdmin):
    list_display = ["user", "challenge", "is_correct", "created_at"]
    list_filter = ["is_correct"]
    list_select_related = ["user", "challenge"]


admin.site.register(Submission, SubmissionAdmin)
