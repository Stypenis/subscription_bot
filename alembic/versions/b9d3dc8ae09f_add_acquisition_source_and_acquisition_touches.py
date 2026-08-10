"""add acquisition_source and acquisition_touches

Revision ID: b9d3dc8ae09f
Revises: 2e324d5170b9
Create Date: 2026-08-10 13:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b9d3dc8ae09f'
down_revision: Union[str, Sequence[str], None] = '2e324d5170b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'bloggers', sa.Column('acquisition_source', sa.String(length=64), nullable=True)
    )
    op.create_table(
        'acquisition_touches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('telegram_user_id', sa.BigInteger(), nullable=False),
        sa.Column('source', sa.String(length=64), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'telegram_user_id', name='uq_acquisition_touches_telegram_user_id'
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('acquisition_touches')
    op.drop_column('bloggers', 'acquisition_source')
