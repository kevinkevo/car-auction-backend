from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import AdminUserViewSet
from .views import deactivate_user


from .views import (
    CustomTokenRefreshView,
    LoginView,
    LogoutView,
    MeView,
    RegisterView,
    google_oauth_callback,
    google_oauth_start,
    ForgotPasswordRequestView,
    PasswordResetConfirmView,
)

router = DefaultRouter()
router.register(r"admin-users", AdminUserViewSet, basename="admin-users")

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("google/", google_oauth_start, name="auth-google"),
    path("google/callback/", google_oauth_callback, name="auth-google-callback"),
    path("token/refresh/", CustomTokenRefreshView.as_view(), name="token-refresh"),
    path("", include(router.urls)),
    path("deactivate/<int:user_id>/", deactivate_user, name="auth-deactivate"),
    path("password/forgot/", ForgotPasswordRequestView.as_view(), name="password-forgot"),
    path("password/reset/<str:token>/", PasswordResetConfirmView.as_view(), name="password-reset"),

]


