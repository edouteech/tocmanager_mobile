from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.schemas.surveillance_recognition import EmployeeFaceRefOut, FaceConfigOut, FaceConfigUpdate
from app.services.face_recognition_service import (
    delete_employee_face_reference,
    enroll_employee_face,
    get_face_config,
    list_employee_face_references,
    purge_employee_faces_for_user,
    set_face_recognition_enabled,
)
from app.services.tenant_context_service import TenantContext

router = APIRouter()
SURVEILLANCE_MANAGERS = ["owner", "store_admin", "manager"]
SURVEILLANCE_ADMINS = ["owner", "store_admin"]


@router.get("/faces/config", response_model=FaceConfigOut)
def get_surveillance_face_config(
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return get_face_config(db, ctx.boutique.id)


@router.patch("/faces/config", response_model=FaceConfigOut)
def patch_surveillance_face_config(
    payload: FaceConfigUpdate,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    return set_face_recognition_enabled(db, ctx, payload.enabled)


@router.get("/faces", response_model=List[EmployeeFaceRefOut])
def get_employee_face_refs(
    user_id: Optional[str] = Query(None),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return list_employee_face_references(db, ctx, user_id=user_id)


@router.post("/faces/employees/{user_id}", response_model=EmployeeFaceRefOut, status_code=status.HTTP_201_CREATED)
async def post_employee_face_ref(
    user_id: str,
    consent_confirmed: bool = Form(False),
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    return enroll_employee_face(
        db,
        ctx,
        user_id,
        raw_bytes,
        file.content_type,
        consent_confirmed=consent_confirmed,
    )


@router.delete("/faces/{ref_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_face_ref(
    ref_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    delete_employee_face_reference(db, ctx, ref_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/faces/employees/{user_id}", response_model=Dict[str, int])
def remove_all_employee_face_refs(
    user_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    count = purge_employee_faces_for_user(db, ctx.boutique.id, user_id)
    db.commit()
    return {"deleted": count}
