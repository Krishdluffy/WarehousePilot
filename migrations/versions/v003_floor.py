from alembic import op
import sqlalchemy as sa

revision = "wp003"
down_revision = "wp002"


def upgrade():
    op.create_table("floor_plans",
        sa.Column("warehouse_id", sa.Integer, sa.ForeignKey("facilities.id"), primary_key=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("layout", sa.JSON, nullable=False))


def downgrade():
    op.drop_table("floor_plans")
