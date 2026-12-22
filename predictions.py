"""Reproducible synthetic scenarios, with no writes to operational records."""
from functools import lru_cache
from hashlib import sha256

import numpy as np
from fastapi import APIRouter, Query

from operations import DB, Site, inventory, robots

router = APIRouter(prefix="/api/v1/warehouses", tags=["Predictive analytics"])


def stream(label):
    return np.random.default_rng(int.from_bytes(sha256(label.encode()).digest()[:8], "big"))


def history(sku, reserved):
    rng = stream("sku:" + sku)
    # Open reservations inform the scenario intensity, not an observed daily rate.
    rate = rng.uniform(.8, 3) + min(reserved, 50) / 4
    days = np.arange(84)
    season = np.array([1.3, 1.15, 1, 1, 1.35, .65, .45])[days % 7]
    return rng.poisson(rate * season * (1 + days * rng.uniform(-.003, .006)))


def features(y):
    return np.column_stack((np.ones(len(y)), y[:, -1], y[:, -7],
                            y[:, -7:].mean(1), y[:, -28:].mean(1),
                            y[:, -28::7].mean(1)))


def predict(y, horizon):
    # Pooled ridge regression. Future lag features use prior predictions only.
    x = np.vstack([features(y[:, :t]) for t in range(28, y.shape[1])])
    target = y[:, 28:].T.ravel()
    weights = np.linalg.solve(x.T @ x + np.diag([0, 5, 5, 5, 5, 5]), x.T @ target)
    for _ in range(horizon):
        y = np.column_stack((y, np.maximum(0, features(y) @ weights)))
    return y[:, -horizon:]


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


@lru_cache
def maintenance_model():
    # Independent simulated robot shifts. Inputs are charge deficit, hours and vibration.
    rng = np.random.default_rng(1600)
    x = np.column_stack((np.ones(3000), rng.random((3000, 3))))
    labels = rng.binomial(1, sigmoid(x @ [-6, 1, 3, 3.5]))
    train, test = x[:2400], x[2400:]
    w = np.zeros(4)
    for _ in range(12):
        prob = sigmoid(train @ w)
        hessian = train.T @ (train * (prob * (1-prob))[:, None]) + np.eye(4)
        w -= np.linalg.solve(hessian, train.T @ (prob - labels[:2400]) + w)
    loss = np.mean((sigmoid(test @ w) - labels[2400:]) ** 2)
    baseline = np.mean((labels[:2400].mean() - labels[2400:]) ** 2)
    return w, round(float(loss), 3), round(float(baseline), 3)


def fleet_outlook(fleet):
    weights, loss, baseline = maintenance_model()
    rows = []
    for robot in fleet:
        rng = stream("robot:" + robot.code)
        hours = int(rng.integers(1, 1001))
        vibration = round(float(rng.uniform(0, 10)), 1)
        risk = sigmoid(weights @ [1, 1-robot.battery/100, hours/1000, vibration/10])
        rows.append(dict(code=robot.code, battery=robot.battery, hours=hours,
                         vibration=vibration, status=robot.status,
                         risk=None if robot.status == "maintenance" else round(float(risk)*100, 1)))
    rows.sort(key=lambda r: -1 if r["risk"] is None else -r["risk"])
    return dict(robots=rows, brier=loss, baseline_brier=baseline)


@router.get("/{warehouse_id}/predictions")
def predictions(site: Site, db: DB, days: int = Query(7, ge=1, le=14)):
    products = inventory(site, db)
    result = dict(synthetic=True, days=days, items=[], daily=[], **fleet_outlook(robots(site, db)))
    if not products:
        return result
    inputs = tuple((p.sku, p.reserved) for p in products)
    compute = demand_model if len(inputs) <= 150 else demand_model.__wrapped__
    forecast, scores = compute(site, inputs, days)
    result.update(scores)
    for p, row in zip(products, forecast):
        depleted = np.flatnonzero(row.cumsum() >= p.available)
        day = 0 if not p.available else int(depleted[0]+1) if depleted.size else None
        result["items"].append(dict(sku=p.sku, name=p.name, available=p.available,
                                    demand=round(float(row.sum()), 1), depletion=day,
                                    shortage=max(0, int(np.ceil(row.sum()))-p.available)))
    result["items"].sort(key=lambda r: (r["depletion"] if r["depletion"] is not None else 99,
                                        -r["shortage"], r["sku"]))
    return result


@lru_cache(maxsize=64)
def demand_model(site, inputs, days):
    y = np.array([history(sku, reserved) for sku, reserved in inputs])
    train, test = y[:, :-14], y[:, -14:]
    validation = predict(train, 14)
    forecast = predict(y, days)
    return forecast, dict(mae=round(float(np.abs(validation-test).mean()), 2),
                  baseline_mae=round(float(np.abs(np.tile(train[:, -7:], 2)-test).mean()), 2),
                  daily=forecast.sum(0).round(1).tolist())
