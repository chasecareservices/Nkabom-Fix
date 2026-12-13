"""fixer photos, years of experience and languages

Revision ID: 9c2e7f4a1b38
Revises: 73497cb13aae
Create Date: 2026-12-13 07:10:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9c2e7f4a1b38'
down_revision: Union[str, Sequence[str], None] = '73497cb13aae'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'fixer_photos',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('storage_key', sa.String(length=200), nullable=False),
        sa.Column('token', sa.String(length=64), nullable=False),
        sa.Column('caption', sa.String(length=200), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('fixer_photos', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_fixer_photos_token'), ['token'], unique=True)
        batch_op.create_index(batch_op.f('ix_fixer_photos_user_id'), ['user_id'], unique=False)
    with op.batch_alter_table('fixer_profiles', schema=None) as batch_op:
        batch_op.add_column(sa.Column('years_experience', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('languages', sa.String(length=200), nullable=True))
    if op.get_bind().dialect.name == "postgresql":  # same rule as every other table: no Data API access
        op.execute('ALTER TABLE "fixer_photos" ENABLE ROW LEVEL SECURITY')


def downgrade() -> None:
    with op.batch_alter_table('fixer_profiles', schema=None) as batch_op:
        batch_op.drop_column('languages')
        batch_op.drop_column('years_experience')
    with op.batch_alter_table('fixer_photos', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_fixer_photos_user_id'))
        batch_op.drop_index(batch_op.f('ix_fixer_photos_token'))
    op.drop_table('fixer_photos')
