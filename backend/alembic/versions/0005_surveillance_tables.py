"""Add surveillance tables (edge_nodes, cameras, video_events, clip_requests) and RLS.

Revision ID: 0005_surveillance_tables
Revises: 0004_idx_vente_items_sync_id
Create Date: 2026-12-09
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.core.rls import build_rls_ddl
from app.models.surveillance import Camera, ClipRequest, EdgeNode, VideoEvent

revision: str = "0005_surveillance_tables"
down_revision: Union[str, None] = "0004_idx_vente_items_sync_id"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SURVEILLANCE_TABLES = ("edge_nodes", "cameras", "video_events", "clip_requests")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    table_objs = [
        EdgeNode.__table__,
        Camera.__table__,
        VideoEvent.__table__,
        ClipRequest.__table__,
    ]
    missing = [tbl for tbl in table_objs if tbl.name not in existing]
    if missing:
        for tbl in missing:
            tbl.create(bind=bind, checkfirst=True)
    if bind.dialect.name == "postgresql":
        for stmt in build_rls_ddl(SURVEILLANCE_TABLES):
            op.execute(sa.text(stmt))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    for tbl in (
        ClipRequest.__table__,
        VideoEvent.__table__,
        Camera.__table__,
        EdgeNode.__table__,
    ):
        if tbl.name in existing:
            tbl.drop(bind=bind, checkfirst=True)
