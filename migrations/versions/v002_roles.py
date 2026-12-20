from alembic import op
import sqlalchemy as sa

revision = "wp002"
down_revision = "wp001"


def upgrade():
    op.create_table("memberships",
        sa.Column("warehouse_id", sa.Integer, sa.ForeignKey("facilities.id"), primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("role", sa.String, nullable=False))


def downgrade():
    op.drop_table("memberships")
