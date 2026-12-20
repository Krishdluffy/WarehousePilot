from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None


def fields():
    return [
        sa.Column("origin", sa.String(80), nullable=False),
        sa.Column("destination", sa.String(80), nullable=False),
        sa.Column("eta", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.CheckConstraint("status IN ('booked','in_transit','delayed','delivered')"),
    ]


def upgrade():
    op.create_table("shipments", sa.Column("id", sa.Integer, primary_key=True),
                    *fields(), sa.Column("archived", sa.Boolean, nullable=False))
    op.create_index("ix_shipments_eta", "shipments", ["eta"])
    op.create_table("shipment_events", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("shipment_id", sa.Integer, sa.ForeignKey("shipments.id"), nullable=False),
                    sa.Column("action", sa.String(20), nullable=False),
                    sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
                    *fields())
    op.create_index("ix_events_shipment_id_id", "shipment_events", ["shipment_id","id"])


def downgrade():
    op.drop_table("shipment_events")
    op.drop_table("shipments")
