from django.contrib import admin

from .models import Announcement


class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ["event", "key", "created_at"]
    list_select_related = ["event"]


admin.site.register(Announcement, AnnouncementAdmin)
