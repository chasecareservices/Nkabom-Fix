"""Rest of Ghana and Rest of Africa zones

Revision ID: b7d41e9a0c52
Revises: 9c2e7f4a1b38
Create Date: 2026-12-13 08:40:00

Adds two wide zones so reports from anywhere in Ghana or Africa are accepted. Greater Accra stays its own zone:
a point goes to the smallest zone that contains it. Zones that already exist (same code) are left alone.
"""
import json
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7d41e9a0c52'
down_revision: Union[str, Sequence[str], None] = '9c2e7f4a1b38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DATA = Path(__file__).resolve().parents[2] / "app" / "data"
ZONES = [
    ("Rest of Ghana", "GH", 30_832_019 - 5_455_692, "ghana.json"),
    ("Rest of Africa", "AF", None, "africa.json"),
]
zones = sa.table("zones", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("code", sa.String),
                 sa.column("population_estimate", sa.Integer), sa.column("boundary_geometry", sa.JSON),
                 sa.column("active", sa.Boolean))


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(bind.execute(sa.select(zones.c.code)).scalars())
    rows = [{"name": name, "code": code, "population_estimate": pop, "active": True,
             "boundary_geometry": json.loads((DATA / filename).read_text())}
            for name, code, pop, filename in ZONES if code not in existing]
    if rows:
        op.bulk_insert(zones, rows)


def downgrade() -> None:
    # Only removes the zones if no report or job points at them.
    bind = op.get_bind()
    for _, code, _, _ in ZONES:
        zid = bind.execute(sa.select(zones.c.id).where(zones.c.code == code)).scalar()
        if zid is None:
            continue
        used = bind.execute(sa.text("SELECT 1 FROM tickets WHERE zone_id = :z UNION ALL "
                                    "SELECT 1 FROM service_jobs WHERE zone_id = :z LIMIT 1"), {"z": zid}).first()
        if used:
            op.execute(zones.update().where(zones.c.id == zid).values(active=False))
        else:
            op.execute(zones.delete().where(zones.c.id == zid))
