"""enable row level security

Supabase exposes every table in the public schema through its Data API (PostgREST). Turning on row
level security with no policies means the anon/authenticated API keys can read nothing; the backend
connects as the table owner, which RLS does not restrict. Harmless on plain PostgreSQL; skipped on SQLite.
New tables must be added to this list in their own migration (tests/test_ops.py checks it).

Revision ID: 88094abd3769
Revises: f82361e1e2b1
Create Date: 2026-12-12 17:23:30.100736

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '88094abd3769'
down_revision: Union[str, Sequence[str], None] = 'f82361e1e2b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TABLES = [
    "alembic_version", "organizations", "users", "zones", "categories", "sla_policies", "tickets", "reports",
    "ticket_events", "attachments", "microfix_projects", "notifications", "feedback", "message_templates",
    "audit_log", "conversation_sessions", "processed_messages",
]


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
