from typing import List

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.schemas.surveillance_recognition import UniformMatchResultOut, UniformReferenceOut
from app.services.storage_service import validate_and_process_image
from app.services.tenant_context_service import TenantContext
from app.services.uniform_recognition_service import (
    delete_uniform_reference,
    list_uniform_references,
    match_uniform_for_boutique,
    resolve_local_uniform_path,
    upload_uniform_reference,
)

router = APIRouter()
SURVEILLANCE_MANAGERS = ["owner", "store_admin", "manager"]
SURVEILLANCE_ADMINS = ["owner", "store_admin"]


@router.get("/uniforms", response_model=List[UniformReferenceOut])
def get_uniform_references(
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    return list_uniform_references(db, ctx)


@router.post("/uniforms", response_model=UniformReferenceOut, status_code=status.HTTP_201_CREATED)
async def post_uniform_reference(
    label: str = Form("Uniforme"),
    angle: str = Form("front"),
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    return upload_uniform_reference(
        db,
        ctx,
        raw_bytes,
        file.content_type,
        label=label,
        angle=angle,
    )


@router.delete("/uniforms/{ref_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_uniform_reference(
    ref_id: str,
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_ADMINS)),
    db: Session = Depends(get_db),
):
    delete_uniform_reference(db, ctx, ref_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/uniforms/files/{boutique_id}/{filename}")
def get_uniform_reference_file(boutique_id: str, filename: str):
    path = resolve_local_uniform_path(boutique_id, filename)
    return FileResponse(path)


@router.post("/uniforms/test-match", response_model=UniformMatchResultOut)
async def post_uniform_test_match(
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(deps.require_tenant_role(SURVEILLANCE_MANAGERS)),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    processed, _, _ = validate_and_process_image(raw_bytes, file.content_type)
    return match_uniform_for_boutique(db, ctx.boutique.id, [processed]).to_dict()
