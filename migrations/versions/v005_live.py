from alembic import op
import sqlalchemy as sa

revision = "wp005"
down_revision = "wp004"


def upgrade():
    op.create_table("shared_shifts",
        sa.Column("warehouse_id", sa.Integer, sa.ForeignKey("facilities.id"), primary_key=True),
        sa.Column("version", sa.String, nullable=False),
        sa.Column("payload", sa.LargeBinary, nullable=False))


def downgrade():
    op.drop_table("shared_shifts")

