from django.urls import path

from . import views

app_name = "submissions"

urlpatterns = [
    path("challenges/<int:pk>/submissions/", views.SubmissionList.as_view(), name="submission_list"),
]
