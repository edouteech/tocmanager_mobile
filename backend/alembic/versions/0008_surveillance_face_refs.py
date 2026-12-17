"""Add employee_face_references table, RLS, and detected_employee fields on video_events.

Revision ID: 0008_surveillance_face_refs
Revises: 0007_surveillance_uniform_refs
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.rls import build_rls_ddl
from app.models.surveillance_recognition import EmployeeFaceReference

revision: str = "0008_surveillance_face_refs"
down_revision: Union[str, None] = "0007_surveillance_uniform_refs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if EmployeeFaceReference.__table__.name not in existing:
        EmployeeFaceReference.__table__.create(bind=bind, checkfirst=True)

    if bind.dialect.name == "postgresql":
        for stmt in build_rls_ddl(("employee_face_references",)):
            op.execute(sa.text(stmt))

    if "video_events" in existing:
        cols = {c["name"] for c in inspector.get_columns("video_events")}
        with op.batch_alter_table("video_events") as batch_op:
            if "detected_employee_ids" not in cols:
                batch_op.add_column(sa.Column("detected_employee_ids", sa.JSON(), nullable=True))
            if "detected_employee_names" not in cols:
                batch_op.add_column(sa.Column("detected_employee_names", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "video_events" in existing:
        cols = {c["name"] for c in inspector.get_columns("video_events")}
        with op.batch_alter_table("video_events") as batch_op:
            for col in ("detected_employee_names", "detected_employee_ids"):
                if col in cols:
                    batch_op.drop_column(col)

    if EmployeeFaceReference.__table__.name in existing:
        EmployeeFaceReference.__table__.drop(bind=bind, checkfirst=True)
