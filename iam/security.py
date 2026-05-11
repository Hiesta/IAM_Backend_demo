from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import bcrypt
import jwt
from django.conf import settings
from django.utils.deprecation import MiddlewareMixin

from .models import AccessRoleRule, RevokedToken, User


#  bcrypt


def hash_password(raw_password: str) -> str:
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(raw_password: str, stored_hash: str) -> bool:
    return bcrypt.checkpw(raw_password.encode("utf-8"), stored_hash.encode("utf-8"))


#  JWT


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    expire_at = now + settings.JWT_LIFETIME
    payload = {
        "sub": str(user.id),
        "role": user.role.code,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expire_at.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


def revoke_token(token_payload: dict[str, Any], user: User) -> None:
    exp = datetime.fromtimestamp(token_payload["exp"], tz=timezone.utc)
    RevokedToken.objects.get_or_create(
        jti=token_payload["jti"], defaults={"user": user, "expires_at": exp}
    )


def is_token_revoked(token_payload: dict[str, Any]) -> bool:
    return RevokedToken.objects.filter(jti=token_payload["jti"]).exists()


#  middleware


@dataclass
class GuestUser:
    id: None = None
    role_code: str = "guest"
    is_authenticated: bool = False
    is_active: bool = False


class JwtAuthMiddleware(MiddlewareMixin):
    def process_request(self, request):
        request.user = GuestUser()
        request.auth_payload = None

        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return

        token = auth_header.removeprefix("Bearer ").strip()
        if not token:
            return

        try:
            payload = decode_token(token)
            if is_token_revoked(payload):
                return
            user = User.objects.select_related("role").get(id=payload["sub"], is_active=True)
            request.user = user
            request.user.is_authenticated = True
            request.auth_payload = payload
        except Exception:
            request.user = GuestUser()
            request.auth_payload = None


#  check_access


@dataclass
class AccessResult:
    allowed: bool
    status_code: int
    detail: str


ACTION_TO_FIELDS = {
    "read": ("read_permission", "read_all_permission"),
    "create": ("create_permission", None),
    "update": ("update_permission", "update_all_permission"),
    "delete": ("delete_permission", "delete_all_permission"),
}


def check_access(
    request_user,
    element_code: str,
    action: str,
    owner_id: Optional[int] = None,
) -> AccessResult:
    if not getattr(request_user, "is_authenticated", False):
        return AccessResult(False, 401, "Authentication credentials were not provided.")

    if not getattr(request_user, "is_active", False):
        return AccessResult(False, 401, "User is inactive.")

    if request_user.role.code == "admin":
        return AccessResult(True, 200, "ok")

    try:
        rule = AccessRoleRule.objects.select_related("element").get(
            role=request_user.role, element__code=element_code
        )
    except AccessRoleRule.DoesNotExist:
        return AccessResult(False, 403, "Forbidden.")

    base_field, all_field = ACTION_TO_FIELDS[action]
    can_base = getattr(rule, base_field)
    can_all = bool(all_field and getattr(rule, all_field))

    if action == "create":
        if can_base or can_all:
            return AccessResult(True, 200, "ok")
        return AccessResult(False, 403, "Forbidden.")

    if action == "read":
        if owner_id is None:
            if can_base or can_all:
                return AccessResult(True, 200, "ok")
            return AccessResult(False, 403, "Forbidden.")
        if can_all:
            return AccessResult(True, 200, "ok")
        if can_base and request_user.id == owner_id:
            return AccessResult(True, 200, "ok")
        return AccessResult(False, 403, "Forbidden.")

    if owner_id is None:
        return AccessResult(False, 403, "Forbidden.")

    if can_all:
        return AccessResult(True, 200, "ok")
    if can_base and request_user.id == owner_id:
        return AccessResult(True, 200, "ok")
    return AccessResult(False, 403, "Forbidden.")
