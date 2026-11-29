"""Kimlik doğrulama: fastapi-users + yerel JSON kullanıcı deposu (R2 şifreli yedekli)."""

import secrets
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi_users import (
    BaseUserManager,
    FastAPIUsers,
    InvalidPasswordException,
    UUIDIDMixin,
    schemas,
)
from fastapi_users.authentication import (
    AuthenticationBackend,
    BearerTransport,
    JWTStrategy,
)
from fastapi_users.db import BaseUserDatabase
from pydantic import BaseModel

from app.core import store
from app.core.config import get_settings


def get_auth_secret() -> str:
    """JWT ve jeton imzalama gizli anahtarını tembel okur; yerelde yoksa kalıcı üretir."""
    s = get_settings()
    if s.auth_secret:
        return s.auth_secret
    secret_file = s.data_dir / ".auth_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if val:
            return val
    val = secrets.token_hex(32)
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    secret_file.write_text(val, encoding="utf-8")
    return val


class UserDoc(BaseModel):
    id: uuid.UUID
    email: str
    hashed_password: str
    is_active: bool = True
    is_superuser: bool = False
    is_verified: bool = False
    display_name: str = ""


class UserRead(schemas.BaseUser[uuid.UUID]):
    display_name: str = ""


class UserCreate(schemas.BaseUserCreate):
    display_name: str = ""


class UserUpdate(schemas.BaseUserUpdate):
    display_name: str | None = None


def list_users() -> list[UserDoc]:
    return [
        UserDoc.model_validate_json(f.read_text(encoding="utf-8")) for f in store.list_user_files()
    ]


class JsonUserDatabase(BaseUserDatabase[UserDoc, uuid.UUID]):
    """DATA_DIR/users/*.json üzerinde çalışan basit fastapi-users adaptörü."""

    async def get(self, id: uuid.UUID) -> UserDoc | None:
        f = store.user_file(str(id))
        return UserDoc.model_validate_json(f.read_text(encoding="utf-8")) if f.exists() else None

    async def get_by_email(self, email: str) -> UserDoc | None:
        target = email.strip().lower()
        for u in list_users():
            if u.email.lower() == target:
                return u
        return None

    async def create(self, create_dict: dict[str, Any]) -> UserDoc:
        data = dict(create_dict)
        data.setdefault("id", uuid.uuid4())
        if "email" in data and isinstance(data["email"], str):
            data["email"] = data["email"].strip().lower()
        user = UserDoc.model_validate(data)
        store.write_user_json(str(user.id), user.model_dump_json(indent=2))
        return user

    async def update(self, user: UserDoc, update_dict: dict[str, Any]) -> UserDoc:
        data = dict(update_dict)
        if "email" in data and isinstance(data["email"], str):
            data["email"] = data["email"].strip().lower()
        updated = user.model_copy(update=data)
        store.write_user_json(str(updated.id), updated.model_dump_json(indent=2))
        return updated

    async def delete(self, user: UserDoc) -> None:
        store.delete_user_file(str(user.id))


class UserManager(UUIDIDMixin, BaseUserManager[UserDoc, uuid.UUID]):
    def __init__(self, user_db: JsonUserDatabase) -> None:
        super().__init__(user_db)
        secret = get_auth_secret()
        self.reset_password_token_secret = secret
        self.verification_token_secret = secret

    async def validate_password(
        self, password: str, user: schemas.BaseUserCreate | UserDoc
    ) -> None:
        if len(password) < 6:
            raise InvalidPasswordException(reason="Parola en az 6 karakter olmalı.")

    async def on_after_register(self, user: UserDoc, request: Request | None = None) -> None:
        if len(list_users()) == 1:
            store.claim_legacy_records(str(user.id))


async def get_user_db() -> AsyncIterator[JsonUserDatabase]:
    yield JsonUserDatabase()


async def get_user_manager(
    user_db: Annotated[JsonUserDatabase, Depends(get_user_db)],
) -> AsyncIterator[UserManager]:
    yield UserManager(user_db)


bearer_transport = BearerTransport(tokenUrl="/api/auth/jwt/login")


def get_jwt_strategy() -> JWTStrategy[UserDoc, uuid.UUID]:
    return JWTStrategy(
        secret=get_auth_secret(),
        lifetime_seconds=get_settings().auth_token_ttl_seconds,
    )


auth_backend = AuthenticationBackend(
    name="jwt",
    transport=bearer_transport,
    get_strategy=get_jwt_strategy,
)

fastapi_users = FastAPIUsers[UserDoc, uuid.UUID](get_user_manager, [auth_backend])
current_active_user = fastapi_users.current_user(active=True)
CurrentUser = Annotated[UserDoc, Depends(current_active_user)]
