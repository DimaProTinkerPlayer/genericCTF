from django.contrib import admin

from .models import Event


class EventAdmin(admin.ModelAdmin):
    list_display = ["title", "start", "end", "organizer"]
    filter_horizontal = ["challenges"]


admin.site.register(Event, EventAdmin)
