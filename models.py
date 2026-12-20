from datetime import date, datetime
from sqlalchemy import ForeignKey, Index, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy import DateTime


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    session_id: Mapped[str | None] = mapped_column(String(64))


class Shipment(Base):
    __tablename__ = "shipments"
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    id: Mapped[int] = mapped_column(primary_key=True)
    origin: Mapped[str] = mapped_column(String(80))
    destination: Mapped[str] = mapped_column(String(80))
    eta: Mapped[date] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(20), default="booked")
    archived: Mapped[bool] = mapped_column(default=False)
    events: Mapped[list["Event"]] = relationship(back_populates="shipment")


class Event(Base):
    __tablename__ = "shipment_events"
    __table_args__ = (Index("ix_events_shipment_id_id", "shipment_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("shipments.id"))
    shipment: Mapped[Shipment] = relationship(back_populates="events")
    action: Mapped[str] = mapped_column(String(20))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    origin: Mapped[str] = mapped_column(String(80))
    destination: Mapped[str] = mapped_column(String(80))
    eta: Mapped[date]
    status: Mapped[str] = mapped_column(String(20))


def record(row, action):
    row.events.append(Event(action=action, origin=row.origin, destination=row.destination,
                            eta=row.eta, status=row.status))
