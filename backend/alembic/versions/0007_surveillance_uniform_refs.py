"""Add uniform_references table, RLS, and uniform detection fields on video_events.

Revision ID: 0007_surveillance_uniform_refs
Revises: 0006_video_recordings_ts
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.rls import build_rls_ddl
from app.models.surveillance_recognition import UniformReference

revision: str = "0007_surveillance_uniform_refs"
down_revision: Union[str, None] = "0006_video_recordings_ts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if UniformReference.__table__.name not in existing:
        UniformReference.__table__.create(bind=bind, checkfirst=True)

    if bind.dialect.name == "postgresql":
        for stmt in build_rls_ddl(("uniform_references",)):
            op.execute(sa.text(stmt))

    if "video_events" in existing:
        cols = {c["name"] for c in inspector.get_columns("video_events")}
        with op.batch_alter_table("video_events") as batch_op:
            if "uniform_detected" not in cols:
                batch_op.add_column(sa.Column("uniform_detected", sa.Boolean(), nullable=True))
            if "uniform_confidence" not in cols:
                batch_op.add_column(sa.Column("uniform_confidence", sa.Float(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "video_events" in existing:
        cols = {c["name"] for c in inspector.get_columns("video_events")}
        with op.batch_alter_table("video_events") as batch_op:
            for col in ("uniform_confidence", "uniform_detected"):
                if col in cols:
                    batch_op.drop_column(col)

    if UniformReference.__table__.name in existing:
        UniformReference.__table__.drop(bind=bind, checkfirst=True)
