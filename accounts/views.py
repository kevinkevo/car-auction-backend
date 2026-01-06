from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework.permissions import IsAdminUser
from rest_framework import viewsets
from rest_framework.decorators import action
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from django.core.mail import send_mail
import jwt
from datetime import datetime, timedelta
from .serializers import AuthResponseSerializer, LoginSerializer, RegisterSerializer, UserSerializer, ForgotPasswordSerializer, ResetPasswordSerializer

User = get_user_model()


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        data = UserSerializer(user).data
        return Response({"user": data}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        payload = AuthResponseSerializer.build_for_user(user)
        return Response(payload, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request) -> Response:
        refresh_token = request.data.get("refresh")
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except Exception:
                # If blacklist fails, still clear client-side token
                pass
        return Response({}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(UserSerializer(request.user).data)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def google_oauth_start(request: HttpRequest):
    """
    Start Google OAuth using social-auth-app-django.

    Frontend calls this endpoint; we redirect to the Google provider.
    """
    return redirect("social:begin", backend="google-oauth2")


def google_oauth_callback(request: HttpRequest):
    """
    Final redirect target after Google OAuth.

    At this point social-auth has authenticated (and created/updated) the user
    and attached it to the request session. We then mint JWT tokens and
    redirect back to the frontend with them in the URL.
    """
    user = getattr(request, "user", None)
    frontend_origin = getattr(settings, "FRONTEND_ORIGIN", "http://localhost:8080")

    if not user or not user.is_authenticated:
        # OAuth failed; redirect with error
        redirect_url = f"{frontend_origin}/login?provider=google&status=error"
        return HttpResponseRedirect(redirect_url)

    payload = AuthResponseSerializer.build_for_user(user)
    access = payload["access"]
    refresh = payload["refresh"]

    # Redirect to frontend with tokens; frontend should read from URL and store.
    redirect_url = (
        f"{frontend_origin}/login/callback?"
        f"provider=google&access={access}&refresh={refresh}"
    )
    return HttpResponseRedirect(redirect_url)


class CustomTokenRefreshView(TokenRefreshView):
    """
    SimpleJWT refresh endpoint, kept at /api/auth/token/refresh/
    to match the frontend axios client.
    """

    permission_classes = [permissions.AllowAny]

from rest_framework import viewsets, status
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.decorators import action
from django.shortcuts import get_object_or_404

class AdminUserViewSet(viewsets.GenericViewSet):
    queryset = User.objects.all().order_by("-date_joined")
    serializer_class = UserSerializer
    permission_classes = [IsAdminUser]

    # ---- NEW: LIST ENDPOINT ----
    def list(self, request):
        users = self.get_queryset()
        serializer = self.serializer_class(users, many=True)
        return Response(serializer.data)

    # ---- Optional: For frontend safety ----
    def retrieve(self, request, pk=None):
        user = get_object_or_404(User, pk=pk)
        serializer = self.serializer_class(user)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def set_role(self, request, pk=None):
        u = self.get_object()

        is_seller = request.data.get("is_seller")
        is_staff = request.data.get("is_staff")

        changed = {}

        if is_seller is not None:
            u.is_seller = bool(is_seller)
            changed["is_seller"] = u.is_seller

        if is_staff is not None:
            u.is_staff = bool(is_staff)
            changed["is_staff"] = u.is_staff

        u.save(update_fields=list(changed.keys()) or None)
        return Response(self.serializer_class(u).data, status=status.HTTP_200_OK)


from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import IsAdminUser
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.response import Response


@api_view(["POST"])
@authentication_classes([JWTAuthentication])
@permission_classes([IsAdminUser])
def deactivate_user(request, user_id):
    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({"error": "User not found"}, status=404)

    # Toggle active status
    user.is_active = not user.is_active
    user.save()

    return Response({
        "message": "User status updated successfully.",
        "user_id": user.id,
        "is_active": user.is_active
    })


from rest_framework.permissions import AllowAny


class ForgotPasswordRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return Response(
                {"message": "If that email exists, a reset link was sent."},
                status=status.HTTP_200_OK,
            )

        payload = {
            "user_id": user.id,
            "exp": datetime.utcnow() + timedelta(minutes=20),
            "iat": datetime.utcnow(),
        }

        token = jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")
        reset_url = f"{settings.FRONTEND_URL}/reset-password/{token}"

        send_mail(
            subject="Reset Your Password",
            message=f"Click the link to reset your password: {reset_url}",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
        )

        return Response(
            {"message": "If that email exists, a reset link was sent."},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, token):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
            user = User.objects.get(id=payload["user_id"])
        except (jwt.ExpiredSignatureError, jwt.DecodeError, User.DoesNotExist):
            return Response({"error": "Invalid or expired token"}, status=400)

        user.set_password(serializer.validated_data["password"])
        user.save()

        return Response({"message": "Password reset successful"}, status=200)

