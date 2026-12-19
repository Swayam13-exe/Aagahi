"""HTTP API: read-only. Standard library and boto3 only."""

import base64
import gzip
import json
import mimetypes
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import boto3
from boto3.dynamodb.conditions import Key

DATA = Path(__file__).parent / "data"
CREDITS = ("Weather data: Open-Meteo.com (CC BY 4.0). Past temperatures: ERA5, "
           "Copernicus Climate Change Service / ECMWF. Station records: NOAA.")
WEB = Path(__file__).parent / "web"
AUDIO_PATTERN = re.compile(r"^[0-9a-f]{64}\.mp3$")
PRESIGN_SECONDS = 15 * 60
TEXT_TYPES = ("text/", "application/json", "application/javascript", "image/svg+xml", "application/xml")
IST = timezone(timedelta(hours=5, minutes=30))
_table = None
_s3 = None


def s3():
    global _s3
    if _s3 is None:
        from botocore.config import Config
        # Regional endpoint: the global one makes signed links for an ap-south-1 bucket fail.
        region = os.environ.get("AWS_REGION", "ap-south-1")
        _s3 = boto3.client("s3", region_name=region, endpoint_url=f"https://s3.{region}.amazonaws.com",
                           config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return _s3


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


CURRENT_UNTIL_HOUR_IST = 9  # a forecast is for the dawn of its target date; after 09:00 IST that morning it is over


def freshness(item, now=None):
    """'current', 'past', 'stale' or 'none'.
    current: from issue (18:00 IST the evening before) until 09:00 IST on the target date.
    past:    the target morning has gone and tonight's run is not yet due (before 18:30 IST). An expected gap.
    stale:   the nightly run was missed (after 18:30 IST there is no item for the next target date), or the
             stored item is marked stale. This is a failure.
    none:    no item at all."""
    if item is None:
        return "none"
    if item.get("status") == "stale":
        return "stale"
    now = (now or datetime.now(timezone.utc)).astimezone(IST)
    ends = datetime.fromisoformat(item["forecast_date"]).replace(hour=CURRENT_UNTIL_HOUR_IST, tzinfo=IST)
    if now < ends:
        return "current"
    return "past" if item["forecast_date"] >= expected_target(now).isoformat() else "stale"


def freshness_note(item, state):
    if state == "past":
        d = datetime.fromisoformat(item["forecast_date"])
        return (f"This forecast was for the morning of {d.day} {d.strftime('%B')}. "
                "Tonight's forecast arrives at about 18:00 IST.")
    if state == "stale":
        return "This forecast is out of date: the latest nightly run did not complete. Do not rely on it."
    return None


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
    note = freshness_note(item, state)
    links = {lang: "/" + key for lang, key in item.get("audio", {}).items()}  # same origin: /audio/{sha256}.mp3
    return respond({**item, "audio_urls": links, "freshness": state, "freshness_note": note})


def health():
    rows = {}
    for station in _load("stations.json"):
        item = latest(station)
        rows[station] = {"forecast_date": item and item["forecast_date"], "issued_at": item and item["issued_at"],
                         "status": item and item["status"], "freshness": freshness(item)}
    # "past" is an expected gap (morning over, tonight's run not yet due). Only stale or none is a failure.
    ok = all(r["freshness"] in ("current", "past") for r in rows.values())
    return respond({"status": "ok" if ok else "degraded", "expected_target_date": expected_target().isoformat(),
                    "stations": rows})


def static_file(relative):
    """Serve a file from the packaged web/ folder, with a content type and cache header."""
    root = WEB.resolve()
    target = (root / relative).resolve()
    if root not in target.parents or not target.is_file():
        return respond({"error": "not found"}, 404)
    kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    data = target.read_bytes()
    text = kind.startswith(TEXT_TYPES)
    # Vendored libraries never change under the same name; our own files may change on any deploy.
    long_lived = target.name.endswith(".min.js")
    headers = {"content-type": f"{kind}; charset=utf-8" if text else kind,
               "cache-control": "public, max-age=86400" if long_lived else "public, max-age=300"}
    if text:
        return {"statusCode": 200, "headers": headers, "body": data.decode("utf-8")}
    return {"statusCode": 200, "headers": headers, "isBase64Encoded": True,
            "body": base64.b64encode(data).decode("ascii")}


def site_config(event):
    """Same-origin config: the API address is wherever this request came from."""
    domain = event.get("requestContext", {}).get("domainName", "")
    base = f"https://{domain}" if domain else ""
    return {"statusCode": 200, "headers": {"content-type": "application/json", "cache-control": "no-cache"},
            "body": json.dumps({"apiBaseUrl": base, "siteUrl": base, "region": "ap-south-1"})}


def audio(file):
    """302 to a 15-minute presigned S3 link. Only audio/{sha256}.mp3 keys are accepted."""
    if not AUDIO_PATTERN.match(file or ""):
        return respond({"error": "not found"}, 404)
    url = s3().generate_presigned_url(
        "get_object", Params={"Bucket": os.environ["AUDIO_BUCKET"], "Key": f"audio/{file}"},
        ExpiresIn=PRESIGN_SECONDS)
    return {"statusCode": 302, "headers": {"location": url, "cache-control": "no-store"}, "body": ""}


GZIP_MIN_BYTES = 1400


def compress(response, event):
    """gzip a text response when the client accepts it. Others pass through unchanged.

    HTTP API needs the compressed bytes as base64 with isBase64Encoded set; the client sees
    ordinary gzip. Responses that are already binary (images) or redirects are left alone.
    """
    body = response.get("body")
    if (response.get("statusCode") != 200 or response.get("isBase64Encoded") or not isinstance(body, str)
            or len(body) < GZIP_MIN_BYTES):
        return response
    headers = {**response["headers"], "vary": "accept-encoding"}
    accepted = (event.get("headers") or {}).get("accept-encoding", "")
    if "gzip" not in accepted.lower():
        return {**response, "headers": headers}
    packed = gzip.compress(body.encode("utf-8"), compresslevel=9, mtime=0)
    return {**response, "headers": {**headers, "content-encoding": "gzip"}, "isBase64Encoded": True,
            "body": base64.b64encode(packed).decode("ascii")}


def handler(event, context):
    return compress(route(event), event)


def route(event):
    path = event.get("rawPath", "")
    if path == "/":
        return static_file("index.html")
    if path.startswith("/assets/"):
        return static_file(path.lstrip("/"))
    if path == "/config.json":
        return site_config(event)
    if path.startswith("/audio/"):
        return audio((event.get("pathParameters") or {}).get("file", path.split("/")[-1]))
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
