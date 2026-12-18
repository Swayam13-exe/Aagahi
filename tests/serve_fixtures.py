"""Shared helpers for tests of the serve path: cached payloads and in-memory AWS fakes."""

import gzip
import json
from datetime import date

from aagahi.config import RAW_DIR


def merged(folder, block):
    """Join the per-winter cached payloads of one station into a single payload."""
    out = None
    for path in sorted(folder.glob("*.json.gz")):
        payload = json.loads(gzip.open(path).read())
        if out is None:
            out = {"latitude": payload["latitude"], "longitude": payload["longitude"],
                   block: {k: list(v) for k, v in payload[block].items()}}
            continue
        for name, values in payload[block].items():
            out[block][name].extend(values)
    return out


def all_payloads():
    stations = {}
    for folder in (RAW_DIR / "station_runs" / "jma_gsm").iterdir():
        stations[folder.name] = (merged(folder, "hourly"), merged(RAW_DIR / "station_era5" / folder.name, "daily"))
    return stations


def fake_fetch(payloads, order, issue_day: date, fail=False):
    """A stand-in for Open-Meteo that answers from cached responses, cut to the live request."""
    def fetch(url, params):
        if fail:
            raise RuntimeError("Open-Meteo unreachable")
        if "previous-runs" in url:
            return [payloads[k][0] for k in order]
        return [payloads[k][1] for k in order]
    return fetch


class FakeTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item, ConditionExpression=None, ReturnValues=None, **_):
        key = (Item["location"], Item["forecast_date"])
        old = self.items.get(key)
        if ConditionExpression and old is not None and old.get("status") == "ok":
            raise RuntimeError("ConditionalCheckFailedException")
        self.items[key] = dict(Item)
        return {"Attributes": dict(old)} if old is not None else {}

    def query(self, KeyConditionExpression, ScanIndexForward=True, Limit=None):
        station = KeyConditionExpression.get_expression()["values"][1]
        rows = sorted((v for (loc, _), v in self.items.items() if loc == station),
                      key=lambda r: r["forecast_date"], reverse=not ScanIndexForward)
        return {"Items": rows[:Limit]}

    def update_item(self, Key, ExpressionAttributeValues, **_):
        row = self.items[(Key["location"], Key["forecast_date"])]
        row["status"] = ExpressionAttributeValues[":s"]
        row["stale_reason"] = ExpressionAttributeValues[":r"]
        row["last_attempt_at"] = ExpressionAttributeValues[":t"]


class FakeS3:
    def __init__(self):
        self.objects = {}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise RuntimeError("An error occurred (404) when calling the HeadObject operation: Not Found")

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Key] = Body


class FakePolly:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0

    def synthesize_speech(self, Text, **_):
        if self.fail:
            raise RuntimeError("Polly down")
        self.calls += 1

        class Stream:
            def read(self):
                return b"mp3:" + Text.encode("utf-8")[:8]
        return {"AudioStream": Stream()}


class FakeSns:
    def __init__(self):
        self.published = []

    def publish(self, **kwargs):
        self.published.append(kwargs)
