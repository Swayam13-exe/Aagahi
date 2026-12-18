"""HTTP API: read-only. Standard library and boto3 only."""

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key

DATA = Path(__file__).parent / "data"
CREDITS = ("Weather data: Open-Meteo.com (CC BY 4.0). Past temperatures: ERA5, "
           "Copernicus Climate Change Service / ECMWF. Station records: NOAA.")
IST = timezone(timedelta(hours=5, minutes=30))
_table = None


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table


def _plain(value):
    if isinstance(value, Decimal):
        return float(value) if value % 1 else int(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def respond(body, status=200):
    body = {**body, "credits": CREDITS} if isinstance(body, dict) else body
    return {"statusCode": status,
            "headers": {"content-type": "application/json", "cache-control": "public, max-age=60"},
            "body": json.dumps(body, ensure_ascii=False)}


def expected_target(now=None):
    """Target date the newest forecast should have: issued 18:00 IST, 30 minutes of grace."""
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    return (now - timedelta(hours=18, minutes=30)).date() + timedelta(days=1)


def latest(station):
    items = table().query(KeyConditionExpression=Key("location").eq(station),
                          ScanIndexForward=False, Limit=1).get("Items", [])
    return _plain(items[0]) if items else None


def freshness(item, now=None):
    if item is None:
        return "none"
    if item.get("status") == "stale" or item["forecast_date"] < expected_target(now).isoformat():
        return "stale"
    return "current"


def locations():
    stations, evidence = _load("stations.json"), _load("evidence_labels.json")
    return respond({"warn_probability": evidence["warn_probability"], "evidence_rule": evidence["rule"],
                    "evidence_note": evidence["note"],
                    "stations": [{"id": k, **v, "evidence": evidence["stations"][k]["tiers"]}
                                 for k, v in stations.items()]})


def forecast(station):
    if station not in _load("stations.json"):
        return respond({"error": f"unknown station '{station}'"}, 404)
    item = latest(station)
    if item is None:
        return respond({"error": "no forecast issued yet", "station": station}, 404)
    item.pop("expires_at", None)
    state = freshness(item)
    note = ("This forecast is out of date: the latest nightly run did not complete. Do not rely on it."
            if state == "stale" else None)
    return respond({**item, "freshness": state, "freshness_note": note})


def health():
    rows = {}
    for station in _load("stations.json"):
        item = latest(station)
        rows[station] = {"forecast_date": item and item["forecast_date"], "issued_at": item and item["issued_at"],
                         "status": item and item["status"], "freshness": freshness(item)}
    ok = all(r["freshness"] == "current" for r in rows.values())
    return respond({"status": "ok" if ok else "degraded", "expected_target_date": expected_target().isoformat(),
                    "stations": rows})


def handler(event, context):
    path = event.get("rawPath", "")
    if path == "/locations":
        return locations()
    if path.startswith("/forecast/"):
        return forecast((event.get("pathParameters") or {}).get("station", path.split("/")[-1]))
    if path == "/replay":
        return respond(_load("replay.json"))
    if path == "/metrics":
        return respond(_load("metrics.json"))
    if path == "/health":
        return health()
    return respond({"error": "not found"}, 404)
