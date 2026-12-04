"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import include, path

from accounts.views import UserRoleView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/users/<int:pk>/role/", UserRoleView.as_view(), name="user_role"),
    path("api/v1/events/", include("events.urls")),
    path("api/v1/", include("challenges.urls")),
    path("api/v1/", include("submissions.urls")),
    path("api/v1/auth/", include("accounts.urls")),
    path("api/v1/scoreboard/", include("scoreboard.urls")),
]
