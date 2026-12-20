"""Persistent, owner-scoped warehouse operations. Demo playback never calls these writes."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from auth import private_store
from models import Base, User
from pydantic import EmailStr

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


class SampleOrder(Base):
    __tablename__ = "sample_orders"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    customer: Mapped[str]
    priority: Mapped[str]
    minute: Mapped[int]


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
    role: str = "administrator"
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


class SampleInfo(Schema):
    customer: str
    priority: str
    minute: int


class OrderView(NewOrder):
    sample: SampleInfo | None = None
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


class Membership(Base):
    __tablename__ = "memberships"
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str]


class Grant(Schema):
    email: EmailStr
    account: PositiveId
    role: Literal["viewer", "operator", "manager"]


def require(*roles):
    def check(warehouse_id: PositiveId, db: DB):
        uid = db.info["uid"]
        facility = db.get(Facility, warehouse_id)
        if facility and facility.owner_id == uid:
            return warehouse_id
        member = db.get(Membership, (warehouse_id, uid))
        if not facility or not member:
            raise HTTPException(404, "Warehouse not found.")
        if member.role not in roles:
            raise HTTPException(403, "Your warehouse role does not permit this action.")
        return warehouse_id
    return check


Site = Annotated[int, Depends(require("viewer", "operator", "manager"))]
Operate = Annotated[int, Depends(require("operator", "manager"))]
Manage = Annotated[int, Depends(require("manager"))]
Admin = Annotated[int, Depends(require())]


@router.get("/{warehouse_id}/members")
def team(site: Admin, db: DB):
    rows = db.execute(select(User.id, User.email, Membership.role).join(
        Membership, Membership.user_id == User.id).where(Membership.warehouse_id == site))
    return [dict(id=i, email=email, role=role) for i, email, role in rows]


@router.put("/{warehouse_id}/members")
def grant(site: Admin, body: Grant, db: DB):
    user = db.get(User, body.account)
    if not user or user.email != body.email.lower() or user.id == db.info["uid"]:
        raise HTTPException(422, "Check the other account ID and email.")
    member = db.get(Membership, (site, user.id)) or Membership(warehouse_id=site, user_id=user.id)
    member.role = body.role
    save(db, member)
    return {"id": user.id, "role": member.role}


@router.delete("/{warehouse_id}/members/{account}")
def revoke(site: Admin, account: PositiveId, db: DB):
    member = db.get(Membership, (site, account))
    if not member:
        raise HTTPException(404, "Member not found.")
    db.delete(member)
    db.commit()
    return {"id": account}


@router.get("", response_model=list[FacilityView])
def facilities(db: DB):
    uid = db.info["uid"]
    rows = db.execute(select(Facility, Membership.role).outerjoin(Membership,
        (Membership.warehouse_id == Facility.id) & (Membership.user_id == uid)
    ).where((Facility.owner_id == uid) | Membership.role.is_not(None)).order_by(Facility.id))
    return [dict(id=w.id, name=w.name, role="administrator" if w.owner_id == uid else role)
            for w, role in rows]


@router.post("", status_code=201, response_model=FacilityView)
def create_facility(body: Name, db: DB):
    return save(db, Facility(owner_id=db.info["uid"], name=body.name))


@router.get("/{warehouse_id}/products", response_model=list[StockView])
@router.get("/{warehouse_id}/inventory", response_model=list[StockView])
def inventory(site: Site, db: DB):
    return db.scalars(select(Product).where(Product.warehouse_id == site).order_by(Product.id)).all()


@router.post("/{warehouse_id}/products", status_code=201, response_model=StockView)
def add_product(site: Manage, body: NewProduct, db: DB):
    return save(db, Product(warehouse_id=site, name=body.name, sku=body.sku.upper(), shelf=body.shelf.upper()))


@router.post("/{warehouse_id}/inventory/{product_id}/receive", response_model=StockView)
def receive(site: Operate, product_id: PositiveId, body: StockChange, db: DB):
    row = db.scalar(update(Product).where(Product.warehouse_id == site, Product.id == product_id)
                    .values(available=Product.available + body.quantity).returning(Product))
    if row is None:
        raise HTTPException(404, "Product not found.")
    db.commit()
    return row


@router.get("/{warehouse_id}/orders", response_model=list[OrderView])
def orders(site: Site, db: DB):
    rows = db.execute(select(Order, SampleOrder).outerjoin(SampleOrder).where(
        Order.warehouse_id == site).order_by(Order.id.desc()))
    return [dict(id=o.id, quantity=o.quantity, product_id=o.product_id,
                 status=o.status, sample=sample) for o, sample in rows]


@router.post("/{warehouse_id}/orders", status_code=201, response_model=OrderView)
def reserve(site: Operate, body: NewOrder, db: DB):
    qty = body.quantity
    result = db.execute(update(Product).where(
        Product.warehouse_id == site, Product.id == body.product_id, Product.available >= qty
    ).values(available=Product.available - qty, reserved=Product.reserved + qty))
    if result.rowcount != 1:
        raise HTTPException(409, "Product unavailable or insufficient stock.")
    return save(db, Order(warehouse_id=site, **body.model_dump()))


@router.post("/{warehouse_id}/orders/{order_id}/{action}", response_model=OrderView)
def close_order(site: Operate, order_id: PositiveId, action: Literal["cancel", "fulfill"], db: DB):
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
def register_robot(site: Manage, body: NewRobot, db: DB):
    return save(db, Robot(warehouse_id=site, code=body.code.upper(), battery=body.battery))


@router.patch("/{warehouse_id}/robots/{robot_id}", response_model=RobotView)
def change_state(site: Operate, robot_id: PositiveId, body: RobotState, db: DB):
    row = db.scalar(update(Robot).where(Robot.warehouse_id == site, Robot.id == robot_id)
                    .values(status=body.status).returning(Robot))
    if row is None:
        raise HTTPException(404, "Robot not found.")
    db.commit()
    return row


from sqlalchemy import JSON
from pydantic import model_validator


class FloorPlan(Base):
    __tablename__ = "floor_plans"
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), primary_key=True)
    version: Mapped[int]
    layout: Mapped[dict] = mapped_column(JSON)


class Placement(Schema):
    x: int = Field(strict=True, ge=0)
    y: int = Field(strict=True, ge=0)
    kind: Literal["Shelf", "Robot", "Charging", "Packing", "Dispatch", "Obstacle"]
    label: Code


class Layout(Schema):
    width: int = Field(strict=True, ge=4, le=40)
    height: int = Field(strict=True, ge=4, le=40)
    version: int = Field(strict=True, ge=0, le=2147483646)
    cells: list[Placement] = Field(max_length=1600)

    @model_validator(mode="after")
    def valid(self):
        positions = set()
        labels = set()
        for cell in self.cells:
            pos = cell.x, cell.y
            key = cell.kind, cell.label.upper()
            if cell.x >= self.width or cell.y >= self.height or pos in positions or key in labels:
                raise ValueError("Invalid placement")
            positions.add(pos)
            labels.add(key)
        return self


@router.get("/{warehouse_id}/floor", response_model=Layout)
def floor(site: Site, db: DB):
    row = db.get(FloorPlan, site)
    if row is None:
        return Layout(width=14, height=9, version=0, cells=[])
    return Layout(version=row.version, **row.layout)


@router.put("/{warehouse_id}/floor", response_model=Layout)
def store_floor(site: Manage, body: Layout, db: DB):
    conflict = HTTPException(409, "Layout changed. Reload the saved floor before editing.")
    values = body.model_dump(exclude={"version"})
    if body.version == 0:
        db.add(FloorPlan(warehouse_id=site, version=1, layout=values))
    else:
        result = db.execute(update(FloorPlan).where(
            FloorPlan.warehouse_id == site, FloorPlan.version == body.version
        ).values(layout=values, version=body.version + 1))
        if result.rowcount != 1:
            raise conflict
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict from None
    return Layout(version=body.version + 1, **values)
