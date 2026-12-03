"""Login, logout and who-am-I for staff."""

from django.urls import path

from . import views

urlpatterns = [
    path("login", views.staff_login, name="staff-login"),
    path("logout", views.staff_logout, name="staff-logout"),
    path("session", views.staff_session, name="staff-session"),
]
