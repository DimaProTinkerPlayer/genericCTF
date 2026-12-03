from django.urls import path

from . import views

app_name = "challenges"

urlpatterns = [
    path("categories/", views.CategoryList.as_view(), name="category_list"),
    path("categories/<int:pk>/", views.CategoryDetail.as_view(), name="category_detail"),
    path("challenges/", views.ChallengeList.as_view(), name="challenge_list"),
    path("challenges/<int:pk>/", views.ChallengeDetail.as_view(), name="challenge_detail"),
    path("challenges/<int:pk>/status/", views.ChallengeStatus.as_view(), name="challenge_status"),
]
