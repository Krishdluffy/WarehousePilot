"""Persistent, owner-scoped warehouse operations. Demo playback never calls these writes."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from auth import private_store
from models import Base

DB = Annotated[Session, Depends(private_store)]
router = APIRouter(prefix="/api/v1/warehouses", tags=["Saved operations"])


class Facility(Base):
    __tablename__ = "facilities"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str]


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("warehouse_id", "sku"),
                      CheckConstraint("available >= 0 AND reserved >= 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    sku: Mapped[str]
    name: Mapped[str]
    shelf: Mapped[str]
    available: Mapped[int] = mapped_column(default=0)
    reserved: Mapped[int] = mapped_column(default=0)


class Robot(Base):
    __tablename__ = "robots"
    __table_args__ = (UniqueConstraint("warehouse_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    code: Mapped[str]
    battery: Mapped[int]
    status: Mapped[str] = mapped_column(default="idle")


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int]
    status: Mapped[str] = mapped_column(default="reserved")


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, from_attributes=True)


Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")]
Quantity = Annotated[int, Field(strict=True, ge=1, le=1000000)]
PositiveId = Annotated[int, Field(gt=0, le=9223372036854775807)]


class Name(Schema):
    name: str = Field(min_length=1, max_length=80)


class FacilityView(Name):
    id: int


class NewProduct(Name):
    sku: Code
    shelf: Code


class StockView(NewProduct):
    id: int
    available: int
    reserved: int


class StockChange(Schema):
    quantity: Quantity


class NewOrder(StockChange):
    product_id: PositiveId


class OrderView(NewOrder):
    id: int
    status: str


class NewRobot(Schema):
    code: Code
    battery: int = Field(default=100, strict=True, ge=0, le=100)


class RobotState(Schema):
    status: Literal["idle", "charging", "maintenance"]


class RobotView(NewRobot, RobotState):
    id: int


def save(db, row):
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That name or code is already in use.") from None
    return row


def owned(warehouse_id: PositiveId, db: DB):
    if not db.scalar(select(Facility.id).where(
            Facility.id == warehouse_id, Facility.owner_id == db.info["uid"])):
        raise HTTPException(404, "Warehouse not found.")
    return warehouse_id


Site = Annotated[int, Depends(owned)]


@router.get("", response_model=list[FacilityView])
def facilities(db: DB):
    return db.scalars(select(Facility).where(Facility.owner_id == db.info["uid"]).order_by(Facility.id)).all()


@router.post("", status_code=201, response_model=FacilityView)
def create_facility(body: Name, db: DB):
    return save(db, Facility(owner_id=db.info["uid"], name=body.name))


@router.get("/{warehouse_id}/products", response_model=list[StockView])
@router.get("/{warehouse_id}/inventory", response_model=list[StockView])
def inventory(site: Site, db: DB):
    return db.scalars(select(Product).where(Product.warehouse_id == site).order_by(Product.id)).all()


@router.post("/{warehouse_id}/products", status_code=201, response_model=StockView)
def add_product(site: Site, body: NewProduct, db: DB):
    return save(db, Product(warehouse_id=site, name=body.name, sku=body.sku.upper(), shelf=body.shelf.upper()))


@router.post("/{warehouse_id}/inventory/{product_id}/receive", response_model=StockView)
def receive(site: Site, product_id: PositiveId, body: StockChange, db: DB):
    row = db.scalar(update(Product).where(Product.warehouse_id == site, Product.id == product_id)
                    .values(available=Product.available + body.quantity).returning(Product))
    if row is None:
        raise HTTPException(404, "Product not found.")
    db.commit()
    return row


@router.get("/{warehouse_id}/orders", response_model=list[OrderView])
def orders(site: Site, db: DB):
    return db.scalars(select(Order).where(Order.warehouse_id == site).order_by(Order.id.desc())).all()


@router.post("/{warehouse_id}/orders", status_code=201, response_model=OrderView)
def reserve(site: Site, body: NewOrder, db: DB):
    qty = body.quantity
    result = db.execute(update(Product).where(
        Product.warehouse_id == site, Product.id == body.product_id, Product.available >= qty
    ).values(available=Product.available - qty, reserved=Product.reserved + qty))
    if result.rowcount != 1:
        raise HTTPException(409, "Product unavailable or insufficient stock.")
    return save(db, Order(warehouse_id=site, **body.model_dump()))


@router.post("/{warehouse_id}/orders/{order_id}/{action}", response_model=OrderView)
def close_order(site: Site, order_id: PositiveId, action: Literal["cancel", "fulfill"], db: DB):
    # Claim the transition before touching stock. Concurrent retries cannot release units twice.
    row = db.scalar(update(Order).where(
        Order.warehouse_id == site, Order.id == order_id, Order.status == "reserved"
    ).values(status="cancelled" if action == "cancel" else "fulfilled").returning(Order))
    if row is None:
        raise HTTPException(409, "No open reservation for that order.")
    result = db.execute(update(Product).where(
        Product.warehouse_id == site, Product.id == row.product_id, Product.reserved >= row.quantity
    ).values(reserved=Product.reserved - row.quantity,
             available=Product.available + (row.quantity if action == "cancel" else 0)))
    if result.rowcount != 1:
        raise HTTPException(409, "Reservation mismatch.")
    db.commit()
    return row


@router.get("/{warehouse_id}/robots", response_model=list[RobotView])
def robots(site: Site, db: DB):
    return db.scalars(select(Robot).where(Robot.warehouse_id == site).order_by(Robot.id)).all()


@router.post("/{warehouse_id}/robots", status_code=201, response_model=RobotView)
def register_robot(site: Site, body: NewRobot, db: DB):
    return save(db, Robot(warehouse_id=site, code=body.code.upper(), battery=body.battery))


@router.patch("/{warehouse_id}/robots/{robot_id}", response_model=RobotView)
def change_state(site: Site, robot_id: PositiveId, body: RobotState, db: DB):
    row = db.scalar(update(Robot).where(Robot.warehouse_id == site, Robot.id == robot_id)
                    .values(status=body.status).returning(Robot))
    if row is None:
        raise HTTPException(404, "Robot not found.")
    db.commit()
    return row
