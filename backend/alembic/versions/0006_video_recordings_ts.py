"""Add video_recordings table and alert timestamp indexing columns on video_events.

Revision ID: 0006_video_recordings_ts
Revises: 0005_surveillance_tables
Create Date: 2026-12-17
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.rls import build_rls_ddl
from app.models.surveillance_recording import VideoRecording

revision: str = "0006_video_recordings_ts"
down_revision: Union[str, None] = "0005_surveillance_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if VideoRecording.__table__.name not in existing:
        VideoRecording.__table__.create(bind=bind, checkfirst=True)

    if bind.dialect.name == "postgresql":
        for stmt in build_rls_ddl(("video_recordings",)):
            op.execute(sa.text(stmt))

    if "video_events" in existing:
        cols = {c["name"] for c in inspector.get_columns("video_events")}
        with op.batch_alter_table("video_events") as batch_op:
            if "recording_id" not in cols:
                batch_op.add_column(sa.Column("recording_id", sa.String(length=36), nullable=True))
            if "alert_timestamp" not in cols:
                batch_op.add_column(sa.Column("alert_timestamp", sa.DateTime(timezone=True), nullable=True))
            if "alert_offset_seconds" not in cols:
                batch_op.add_column(sa.Column("alert_offset_seconds", sa.Float(), nullable=True))

        indexes = {idx.get("name") for idx in inspector.get_indexes("video_events")}
        if "ix_video_events_recording_id" not in indexes:
            op.create_index("ix_video_events_recording_id", "video_events", ["recording_id"])

        if bind.dialect.name == "postgresql":
            fks = {fk.get("name") for fk in inspector.get_foreign_keys("video_events")}
            if "fk_video_events_recording_id" not in fks:
                op.create_foreign_key(
                    "fk_video_events_recording_id",
                    "video_events",
                    "video_recordings",
                    ["recording_id"],
                    ["id"],
                    ondelete="SET NULL",
                )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "video_events" in existing:
        if bind.dialect.name == "postgresql":
            fks = {fk.get("name") for fk in inspector.get_foreign_keys("video_events")}
            if "fk_video_events_recording_id" in fks:
                op.drop_constraint("fk_video_events_recording_id", "video_events", type_="foreignkey")
        indexes = {idx.get("name") for idx in inspector.get_indexes("video_events")}
        if "ix_video_events_recording_id" in indexes:
            op.drop_index("ix_video_events_recording_id", table_name="video_events")
        cols = {c["name"] for c in inspector.get_columns("video_events")}
        with op.batch_alter_table("video_events") as batch_op:
            for col in ("alert_offset_seconds", "alert_timestamp", "recording_id"):
                if col in cols:
                    batch_op.drop_column(col)

    if VideoRecording.__table__.name in existing:
        VideoRecording.__table__.drop(bind=bind, checkfirst=True)
