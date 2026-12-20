from alembic import op
import sqlalchemy as sa

revision = "wp006"
down_revision = "wp005"


def upgrade():
    op.create_table("warehouse_jobs",
        sa.Column("id",sa.String,primary_key=True),
        sa.Column("warehouse_id",sa.Integer,sa.ForeignKey("facilities.id"),index=True,nullable=False),
        sa.Column("requester",sa.Integer,sa.ForeignKey("users.id"),nullable=False),
        sa.Column("slot",sa.Integer,unique=True),
        sa.Column("kind",sa.String,nullable=False),
        sa.Column("status",sa.String,nullable=False),
        sa.Column("created",sa.Float,nullable=False),
        sa.Column("due",sa.Float,nullable=False),
        sa.Column("attempts",sa.Integer,nullable=False),
        sa.Column("progress",sa.Integer,nullable=False),
        sa.Column("result",sa.JSON,nullable=False))


def downgrade():
    op.drop_table("warehouse_jobs")

