from typing import Any, Dict
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.models import StoreSetting, AuditLog
from app.schemas.entities import StoreSettings
from app.services.tenant_context_service import TenantContext

router = APIRouter()

DEFAULT_SETTINGS = {
    "store_name": "TocManager Store",
    "currency": "XOF",
    "country": "Bénin",
    "phone": "",
    "email": "",
    "address": "",
    "tax_rate": "0.0",
    "low_stock_threshold": "5.0",
    "rccm": "",
    "nif": "",
}


def _boutique_defaults(ctx: TenantContext) -> Dict[str, str]:
    base = dict(DEFAULT_SETTINGS)
    base["store_name"] = ctx.boutique.name or DEFAULT_SETTINGS["store_name"]
    base["currency"] = ctx.boutique.currency or DEFAULT_SETTINGS["currency"]
    base["country"] = ctx.boutique.country or DEFAULT_SETTINGS["country"]
    base["phone"] = ctx.boutique.phone or ""
    base["email"] = ctx.boutique.email or ""
    base["address"] = ctx.boutique.address or ""
    return base


@router.get("", response_model=StoreSettings)
def get_store_settings(
    ctx: TenantContext = Depends(deps.get_tenant_context),
    db: Session = Depends(get_db),
) -> Any:
    """Récupère les paramètres de la boutique active."""
    rows = db.query(StoreSetting).filter(StoreSetting.boutique_id == ctx.boutique.id).all()
    settings_dict = _boutique_defaults(ctx)
    for r in rows:
        settings_dict[r.key] = r.value

    return StoreSettings(
        store_name=settings_dict.get("store_name", DEFAULT_SETTINGS["store_name"]),
        currency=settings_dict.get("currency", DEFAULT_SETTINGS["currency"]),
        country=settings_dict.get("country") or ctx.boutique.country or DEFAULT_SETTINGS["country"],
        phone=settings_dict.get("phone") or None,
        email=settings_dict.get("email") or None,
        address=settings_dict.get("address") or None,
        tax_rate=float(settings_dict.get("tax_rate", "0.0") or 0.0),
        low_stock_threshold=float(settings_dict.get("low_stock_threshold", "5.0") or 5.0),
        rccm=settings_dict.get("rccm") or None,
        nif=settings_dict.get("nif") or None,
    )


@router.put("", response_model=StoreSettings)
def update_store_settings(
    settings_in: StoreSettings,
    ctx: TenantContext = Depends(deps.require_tenant_role(["owner", "store_admin"])),
    db: Session = Depends(get_db),
) -> Any:
    """Met à jour les paramètres propres à la boutique active."""
    current_user = ctx.user
    now = datetime.now(timezone.utc)
    resolved_country = settings_in.country or ctx.boutique.country or DEFAULT_SETTINGS["country"]
    in_dict = {
        "store_name": settings_in.store_name,
        "currency": settings_in.currency,
        "country": resolved_country,
        "phone": settings_in.phone or "",
        "email": settings_in.email or "",
        "address": settings_in.address or "",
        "tax_rate": str(settings_in.tax_rate),
        "low_stock_threshold": str(settings_in.low_stock_threshold),
        "rccm": settings_in.rccm or "",
        "nif": settings_in.nif or "",
    }

    for k, v in in_dict.items():
        existing = (
            db.query(StoreSetting)
            .filter(StoreSetting.boutique_id == ctx.boutique.id, StoreSetting.key == k)
            .first()
        )
        if existing:
            existing.value = v
            existing.updated_at = now
        else:
            db.add(StoreSetting(boutique_id=ctx.boutique.id, key=k, value=v, updated_at=now))

    ctx.boutique.name = settings_in.store_name
    ctx.boutique.currency = settings_in.currency
    ctx.boutique.country = resolved_country
    ctx.boutique.phone = settings_in.phone or None
    ctx.boutique.email = settings_in.email or None
    ctx.boutique.address = settings_in.address or None

    db.add(AuditLog(
        boutique_id=ctx.boutique.id,
        user_id=current_user.id,
        user_name=current_user.full_name or current_user.username,
        action="SETTINGS_UPDATE",
        entity_type="settings",
        entity_id=ctx.boutique.id,
        details=in_dict,
        created_at=now,
    ))
    db.commit()
    return settings_in.model_copy(update={"country": resolved_country})
