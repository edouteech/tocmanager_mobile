from datetime import datetime, timedelta, timezone
import hmac
from typing import Any, Dict, Optional
from urllib.parse import parse_qs

from fastapi import HTTPException, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.permissions import has_surveillance_live_access
from app.models import Camera
from app.schemas.surveillance_live import MediaMtxAuthRequest
from app.services.surveillance_clip_service import apply_rls_boutique, authenticate_edge_node
from app.services.tenant_context_service import TenantContext


def issue_live_stream_token(
    db: Session, ctx: TenantContext, camera_id: str
) -> Dict[str, Any]:
    if not has_surveillance_live_access(ctx.role, ctx.user.permissions):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès au direct vidéo réservé aux comptes autorisés (surveillance.live).",
        )

    cam = (
        db.query(Camera)
        .filter(
            Camera.id == camera_id,
            Camera.boutique_id == ctx.boutique.id,
            Camera.is_active == True,
        )
        .first()
    )
    if not cam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caméra introuvable.")
    if ctx.assigned_magasin_ids and cam.magasin_id not in ctx.assigned_magasin_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès refusé à cette caméra pour votre périmètre magasin.",
        )

    ttl = max(30, int(settings.SURVEILLANCE_LIVE_TOKEN_TTL_SECONDS))
    now = datetime.now(timezone.utc)
    payload = {
        "sub": ctx.user.id,
        "purpose": "surveillance_live",
        "camera_id": cam.id,
        "stream_key": cam.stream_key,
        "boutique_id": cam.boutique_id,
        "magasin_id": cam.magasin_id,
        "exp": now + timedelta(seconds=ttl),
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

    webrtc_base = (settings.SURVEILLANCE_LIVE_WEBRTC_BASE_URL or "").strip().rstrip("/")
    hls_base = (settings.SURVEILLANCE_LIVE_HLS_BASE_URL or "").strip().rstrip("/")
    webrtc_url = f"{webrtc_base}/{cam.stream_key}/whep?token={token}" if webrtc_base else None
    hls_url = f"{hls_base}/{cam.stream_key}/index.m3u8?token={token}" if hls_base else None

    return {
        "token": token,
        "stream_key": cam.stream_key,
        "webrtc_url": webrtc_url,
        "hls_url": hls_url,
        "expires_in": ttl,
        "live_configured": bool(webrtc_url or hls_url),
    }


def _extract_param(qs: Dict[str, list[str]], *fallbacks: Optional[str], key: str) -> Optional[str]:
    values = qs.get(key) or []
    for v in values:
        if v and v.strip():
            return v.strip()
    for candidate in fallbacks:
        if candidate and candidate.strip():
            return candidate.strip()
    return None


def authorize_mediamtx_request(
    db: Session,
    payload: MediaMtxAuthRequest,
    webhook_secret_header: Optional[str] = None,
) -> Dict[str, Any]:
    expected_secret = (settings.SURVEILLANCE_MEDIAMTX_WEBHOOK_SECRET or "").strip()
    if expected_secret:
        if not hmac.compare_digest(webhook_secret_header or "", expected_secret):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Signature webhook MediaMTX invalide.",
            )

    stream_key = payload.path.strip().strip("/")
    action = payload.action.strip().lower()
    if not stream_key:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chemin de flux manquant.")

    qs = parse_qs(payload.query or "", keep_blank_values=False)

    if action == "publish":
        edge_token = _extract_param(qs, payload.password, payload.token, key="edge_token")
        if not edge_token:
            edge_token = _extract_param(qs, key="token")
        if not edge_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token boîtier requis.")

        node = authenticate_edge_node(db, edge_token)
        cam = (
            db.query(Camera)
            .filter(
                Camera.boutique_id == node.boutique_id,
                Camera.magasin_id == node.magasin_id,
                Camera.stream_key == stream_key,
                Camera.is_active == True,
            )
            .first()
        )
        if not cam:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Flux non déclaré pour ce boîtier EdgeNode.",
            )
        if cam.status != "online":
            cam.status = "online"
            db.commit()
        return {"allowed": True, "role": "publisher", "stream_key": stream_key}

    if action in ("read", "playback"):
        live_token = _extract_param(qs, payload.token, payload.password, key="token")
        if not live_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton de visionnage requis.")
        try:
            claims = jwt.decode(live_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except JWTError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Jeton direct invalide ou expiré.")

        if claims.get("purpose") != "surveillance_live":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Portée de jeton invalide.")
        if claims.get("stream_key") != stream_key:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Jeton non valide pour cette caméra.",
            )

        boutique_id = str(claims.get("boutique_id") or "")
        camera_id = str(claims.get("camera_id") or "")
        apply_rls_boutique(db, boutique_id)
        cam = (
            db.query(Camera)
            .filter(
                Camera.id == camera_id,
                Camera.boutique_id == boutique_id,
                Camera.is_active == True,
            )
            .first()
        )
        if not cam:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Caméra désactivée ou supprimée.",
            )
        return {"allowed": True, "role": "viewer", "stream_key": stream_key}

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Action MediaMTX non autorisée.")
