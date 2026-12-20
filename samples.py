"""Generate an independent, fully reserved sample backlog per request."""
from typing import Literal

import numpy as np
from faker import Faker
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from auth import throttle
from operations import (DB, Facility, FacilityView, FloorPlan, Layout, Order,
                        Product, Robot, SampleOrder, Schema)

router = APIRouter(prefix="/api/v1/warehouses", tags=["Sample data"])
CATALOG = ("Mouse", "Keyboard", "Webcam", "USB cable", "Phone case", "Desk lamp",
           "Headset", "Charger", "Power bank", "Tripod", "Laptop stand", "USB hub",
           "Microphone", "Tablet sleeve", "Flash drive", "Earbuds", "HDMI cable",
           "Travel adapter", "Speaker", "Card reader", "Mouse pad", "Cable ties",
           "Dock", "Stylus", "Monitor arm", "Light bar", "Camera bag", "Router",
           "Screen guard", "Battery pack")


class Scenario(Schema):
    seed: int = Field(default=42, strict=True, ge=0, le=999999)
    scenario: Literal["Normal", "Surge", "Breakdown"] = "Normal"


@router.post("/generate", response_model=FacilityView, status_code=201,
             dependencies=[Depends(throttle)])
def generate(body: Scenario, db: DB):
    uid = db.info["uid"]
    name = f"Sample {body.scenario} #{body.seed}"
    # Number repeated runs independently of the random streams.
    count = db.scalar(select(func.count()).select_from(Facility).where(
        Facility.owner_id == uid, Facility.name.like(name + " [%")))
    warehouse = Facility(owner_id=uid, name=f"{name} [{count+1}]")
    db.add(warehouse)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Sample name in use. Try another seed.") from None
    site = warehouse.id
    rng = np.random.default_rng(body.seed)
    fake = Faker("en_US")
    fake.seed_instance(body.seed)
    cells = []

    def place(kind, label, x, y):
        cells.append(dict(kind=kind, label=label, x=x, y=y))

    products = []
    for i, item in enumerate(CATALOG):
        row, col = divmod(i, 10)
        shelf = f"{chr(65+row)}{col+1:02}"
        place("Shelf", shelf, 2+col+2*(col//5), 2+row*3)
        products.append(Product(warehouse_id=site, sku=f"SKU-{i+1:03}", name=item,
                                shelf=shelf, available=int(rng.integers(6, 81)), reserved=0))
    db.add_all(products)
    for i in range(5):
        code = f"R{i+1:02}"
        place("Robot", code, 2+i*3, 6)
        failed = body.scenario == "Breakdown" and i == 0
        db.add(Robot(warehouse_id=site, code=code, battery=int(rng.integers(35,101)),
                     status="maintenance" if failed else "idle"))
    for i in range(2):
        place("Charging", f"C{i+1}", 2+i*3, 0)
        place("Packing", f"P{i+1}", 4+i*5, 10)
    place("Dispatch", "D1", 14, 10)
    layout = Layout(width=16, height=12, cells=cells, version=1)
    db.add(FloorPlan(warehouse_id=site, version=1, layout=layout.model_dump(exclude={"version"})))
    db.flush()

    surge = body.scenario == "Surge"
    minutes = (rng.normal(30, 6, 90).clip(0,59) if surge else rng.integers(0,60,30))
    backlog = []
    for minute in sorted(minutes):
        item = products[int(rng.integers(0, 6 if surge and rng.random()<0.7 else 30))]
        qty = int(rng.integers(1, 5))
        item.reserved += qty
        order = Order(warehouse_id=site, product_id=item.id, quantity=qty)
        db.add(order)
        backlog.append((order, SampleOrder(customer=fake.name(), minute=int(minute),
            priority=str(rng.choice(["High","Normal","Low"], p=[0.2,0.65,0.15])))))
    db.flush()
    for order, detail in backlog:
        detail.order_id = order.id
        db.add(detail)
    db.commit()
    return warehouse
