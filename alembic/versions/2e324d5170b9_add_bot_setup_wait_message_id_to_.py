"""add bot_setup_wait_message_id to bloggers

Revision ID: 2e324d5170b9
Revises: 66f2f9351e47
Create Date: 2026-08-04 18:45:36.082860

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2e324d5170b9'
down_revision: Union[str, Sequence[str], None] = '66f2f9351e47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('bloggers', sa.Column('bot_setup_wait_message_id', sa.BigInteger(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('bloggers', 'bot_setup_wait_message_id')
