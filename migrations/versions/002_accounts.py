from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("email", sa.String(254), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("session_id", sa.String(64)),
        sa.CheckConstraint("role IN ('owner','member')"))
    condition = sa.text("role = 'owner'")
    op.create_index("one_owner", "users", ["role"], unique=True,
                    sqlite_where=condition, postgresql_where=condition)
    with op.batch_alter_table("shipments") as batch:
        batch.add_column(sa.Column("owner_id", sa.Integer, nullable=True))
        batch.create_foreign_key("fk_shipment_user", "users", ["owner_id"], ["id"])
        batch.create_index("ix_shipments_owner_id", ["owner_id","id"])


def downgrade():
    with op.batch_alter_table("shipments") as batch:
        batch.drop_index("ix_shipments_owner_id")
        batch.drop_constraint("fk_shipment_user", type_="foreignkey")
        batch.drop_column("owner_id")
    op.drop_table("users")
