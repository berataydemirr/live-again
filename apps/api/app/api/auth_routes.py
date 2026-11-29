"""Kimlik doğrulama durum ucu: giriş ekranının tek/çok kullanıcıya uyarlanması için."""

from fastapi import APIRouter

from app.core.auth import list_users
from app.schemas.models import AuthStatus

auth_status_router = APIRouter(prefix="/api/auth", tags=["auth"])


@auth_status_router.get("/status", response_model=AuthStatus)
def auth_status() -> AuthStatus:
    users = list_users()
    if not users:
        return AuthStatus(mode="setup", user_count=0)
    if len(users) == 1:
        u = users[0]
        return AuthStatus(
            mode="single",
            user_count=1,
            single_user_email=u.email,
            single_user_display_name=u.display_name or u.email.split("@")[0],
        )
    return AuthStatus(mode="multi", user_count=len(users))
