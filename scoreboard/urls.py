from django.urls import path

from . import views

app_name = "scoreboard"

urlpatterns = [path("", views.Scoreboard.as_view(), name="scoreboard")]
