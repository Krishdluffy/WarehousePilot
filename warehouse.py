"""Synthetic floor layout for the first workspace preview."""
from fastapi import APIRouter, Depends
from auth import current

router = APIRouter(prefix="/api/v1/warehouses", tags=["Warehouse"])


@router.get("/preview", dependencies=[Depends(current)])
def preview():
    cells = []
    for row, zone in enumerate("ABC"):
        for col in range(6):
            cells.append(dict(id=f"{zone}{col+1:02}", kind="Shelf",
                              x=2+col*2, y=2+row*2))
    for i, (x, y, battery) in enumerate([(3, 3, 95), (9, 5, 62), (6, 7, 78)], 1):
        cells.append(dict(id=f"R{i:02}", kind="Robot", x=x, y=y, battery=battery))
    for i in (1, 2):
        cells.append(dict(id=f"P{i:02}", kind="Packing", x=i*5, y=8))
    return {"name": "West fulfillment center", "cells": cells}
