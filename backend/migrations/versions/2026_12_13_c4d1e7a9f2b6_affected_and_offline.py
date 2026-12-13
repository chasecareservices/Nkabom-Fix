"""'affects me too' taps, public issue ids and re-send protection for reports

Revision ID: c4d1e7a9f2b6
Revises: b88563d73240
Create Date: 2026-12-13 12:30:00.000000

"""
import secrets
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d1e7a9f2b6'
down_revision: Union[str, Sequence[str], None] = 'b88563d73240'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('ticket_supports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ticket_id', sa.Integer(), nullable=False),
    sa.Column('supporter_key', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['ticket_id'], ['tickets.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('ticket_id', 'supporter_key', name='uq_ticket_support')
    )
    with op.batch_alter_table('ticket_supports', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ticket_supports_ticket_id'), ['ticket_id'], unique=False)

    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.add_column(sa.Column('client_ref', sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint('uq_reports_client_ref', ['client_ref'])

    with op.batch_alter_table('tickets', schema=None) as batch_op:
        batch_op.add_column(sa.Column('public_ref', sa.String(length=16), nullable=True))

    # Every existing ticket gets its own random public id.
    bind = op.get_bind()
    ids = [row[0] for row in bind.execute(sa.text("SELECT id FROM tickets"))]
    for ticket_id in ids:
        bind.execute(sa.text("UPDATE tickets SET public_ref = :r WHERE id = :i"),
                     {"r": secrets.token_urlsafe(9), "i": ticket_id})

    with op.batch_alter_table('tickets', schema=None) as batch_op:
        batch_op.alter_column('public_ref', existing_type=sa.String(length=16), nullable=False)
        batch_op.create_index(batch_op.f('ix_tickets_public_ref'), ['public_ref'], unique=True)

    if bind.dialect.name == "postgresql":  # same rule as every other table: no Data API access
        op.execute('ALTER TABLE "ticket_supports" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('tickets', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_tickets_public_ref'))
        batch_op.drop_column('public_ref')

    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.drop_constraint('uq_reports_client_ref', type_='unique')
        batch_op.drop_column('client_ref')

    with op.batch_alter_table('ticket_supports', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_ticket_supports_ticket_id'))

    op.drop_table('ticket_supports')
