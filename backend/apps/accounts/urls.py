from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy
from . import views

urlpatterns = [
    path("login/", views.RoleBasedLoginView.as_view(), name="login"),
    path("register/", views.customer_register, name="public_customer_register"),
    path("profile/", views.customer_profile, name="customer_profile"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("password-change/", auth_views.PasswordChangeView.as_view(success_url="/"), name="password_change"),
    path("password-reset/", auth_views.PasswordResetView.as_view(success_url=reverse_lazy("password_reset_done")), name="password_reset"),
    path("password-reset/done/", auth_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("reset/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(success_url=reverse_lazy("password_reset_complete")), name="password_reset_confirm"),
    path("reset/done/", auth_views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("lock/", views.lock_screen, name="lock"),
    path("lock-now/", views.lock_now, name="lock_now"),
    path("pin/", views.set_pin, name="set_pin"),
    path("pin/remove/", views.remove_pin, name="remove_pin"),
]
