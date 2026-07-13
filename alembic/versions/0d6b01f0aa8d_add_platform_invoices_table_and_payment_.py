"""add platform_invoices table and payments.platform_invoice_id (BILL-01/02, D-02)

Revision ID: 0d6b01f0aa8d
Revises: cb319b739193
Create Date: 2026-07-13 20:22:42.456546

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0d6b01f0aa8d'
down_revision: Union[str, Sequence[str], None] = 'cb319b739193'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'platform_invoices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('blogger_id', sa.Integer(), nullable=False),
        sa.Column('period_start', sa.DateTime(timezone=True), nullable=False),
        sa.Column('period_end', sa.DateTime(timezone=True), nullable=False),
        sa.Column('confirmed_count', sa.Integer(), nullable=False),
        sa.Column('commission_amount', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(
            ['blogger_id'], ['bloggers.id'], name='fk_platform_invoices_blogger_id_bloggers'
        ),
        sa.PrimaryKeyConstraint('id', name='pk_platform_invoices'),
        sa.UniqueConstraint(
            'blogger_id', 'period_start', name='uq_platform_invoices_blogger_period_start'
        ),
    )
    op.create_index(
        op.f('ix_platform_invoices_blogger_id'), 'platform_invoices', ['blogger_id'], unique=False
    )
    op.add_column('payments', sa.Column('platform_invoice_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'fk_payments_platform_invoice_id_platform_invoices',
        'payments',
        'platform_invoices',
        ['platform_invoice_id'],
        ['id'],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        'fk_payments_platform_invoice_id_platform_invoices', 'payments', type_='foreignkey'
    )
    op.drop_column('payments', 'platform_invoice_id')
    op.drop_index(op.f('ix_platform_invoices_blogger_id'), table_name='platform_invoices')
    op.drop_table('platform_invoices')
