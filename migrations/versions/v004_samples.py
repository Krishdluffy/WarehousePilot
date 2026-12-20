from alembic import op
import sqlalchemy as sa

revision = "wp004"
down_revision = "wp003"


def upgrade():
    op.create_table("sample_orders",
        sa.Column("order_id", sa.Integer, sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("customer", sa.String, nullable=False),
        sa.Column("priority", sa.String, nullable=False),
        sa.Column("minute", sa.Integer, nullable=False))


def downgrade():
    op.drop_table("sample_orders")
