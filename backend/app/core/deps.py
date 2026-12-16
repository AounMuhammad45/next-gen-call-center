from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.auth import User
from app.models.support import AuditLog
from app.models.tenant import Tenant

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentContext:
    def __init__(self, user: User, tenant: Optional[Tenant] = None):
        self.user = user
        self.tenant = tenant
        self.user_id = user.id
        self.role = user.role_name
        self.tenant_id = user.tenant_id


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    token: Optional[str] = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif request.cookies.get("access_token"):
        token = request.cookies.get("access_token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token payload")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User inactive or not found")

    return user


def get_tenant_context(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CurrentContext:
    """
    Enforces strict tenant isolation for all tenant-scoped endpoints.
    Platform super_admins cannot accidentally leak into tenant endpoints without explicit tenant context,
    and tenant users are strictly locked to their own active tenant.
    """
    if user.role_name == "super_admin":
        return CurrentContext(user=user, tenant=None)

    if not user.tenant_id:
        raise HTTPException(status_code=403, detail="User is not bound to a tenant")

    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id, Tenant.is_deleted.is_(False)).first()
    if not tenant:
        raise HTTPException(status_code=403, detail="Tenant not found")

    if tenant.status == "suspended":
        raise HTTPException(status_code=403, detail="Company account is suspended. Contact platform support.")
    if tenant.status == "pending":
        raise HTTPException(status_code=403, detail="Company account is pending platform approval.")
    if tenant.status == "deleted":
        raise HTTPException(status_code=403, detail="Company account is deactivated.")

    return CurrentContext(user=user, tenant=tenant)


def require_tenant_user(ctx: CurrentContext = Depends(get_tenant_context)) -> CurrentContext:
    if not ctx.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant-scoped account required for this endpoint")
    return ctx


def require_roles(*allowed_roles: str):
    def _checker(ctx: CurrentContext = Depends(get_tenant_context)) -> CurrentContext:
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}",
            )
        return ctx

    return _checker


def log_audit(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    user: Optional[User] = None,
    tenant_id: Optional[str] = None,
    details: Optional[dict] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        tenant_id=tenant_id if tenant_id is not None else (user.tenant_id if user else None),
        actor_user_id=user.id if user else None,
        actor_email=user.email if user else None,
        actor_role=user.role_name if user else None,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details=details or {},
    )
    db.add(entry)
    return entry
