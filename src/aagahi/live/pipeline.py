"""The nightly forecast: fetch, build features, predict, advise, store, alert.

Rules: nothing is invented. If an input is missing or a fetch fails, no new values are written
for the station and its latest stored item is marked stale. Everything outside (DynamoDB, S3,
Polly, SNS, Open-Meteo) is passed in, so tests can replace it.
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from aagahi.config import IST_OFFSET, STATIONS, TIER_NAMES
from aagahi.live.advisory import LANGUAGES, audio_key, compose, display_percent, warned_tier
from aagahi.live.features import MissingInputs, build_row
from aagahi.live.openmeteo import fetch_live, same_grid

log = logging.getLogger("aagahi")
TTL_DAYS = 90
VOICE = "Kajal"
POLLY_LANGUAGE = {"en": "en-IN", "hi": "hi-IN"}
TRANSLATION_NOTE = "hi and gu drafted by Claude, pending proofreading"
CAVEAT_EN = ("Air temperature in a weather shelter. Ground frost can occur at higher readings.")


@dataclass
class Deps:
    table: object
    model: object
    grid: dict
    evidence: dict
    templates: dict
    fetch: object = None  # fetch(url, params) -> json
    polly: object = None
    s3: object = None
    sns: object = None
    audio_bucket: str = ""
    topic_arn: str = ""


def _decimal(value):
    return json.loads(json.dumps(value), parse_float=Decimal)


def deployed_stations() -> dict:
    return {k: s for k, s in STATIONS.items() if s.deployed}


def synthesize(deps: Deps, language: str, text: str):
    """Cached Polly mp3. Returns the S3 key, or None if audio could not be made."""
    key = audio_key(POLLY_LANGUAGE[language], VOICE, text)
    try:
        try:
            deps.s3.head_object(Bucket=deps.audio_bucket, Key=key)
            return key
        except Exception as error:  # not found (or no permission): try to create it
            if "404" not in str(error) and "Not Found" not in str(error):
                raise
        audio = deps.polly.synthesize_speech(
            Text=text, OutputFormat="mp3", VoiceId=VOICE, Engine="neural",
            LanguageCode=POLLY_LANGUAGE[language])["AudioStream"].read()
        deps.s3.put_object(Bucket=deps.audio_bucket, Key=key, Body=audio, ContentType="audio/mpeg")
        return key
    except Exception:
        log.exception("audio failed for %s", language)
        return None


def make_item(deps: Deps, station: str, target, forecast: dict, now: datetime) -> dict:
    meta = deps.model.meta
    thresholds = meta["tiers"]
    tier = warned_tier(forecast["warned"])
    evidence = deps.evidence["stations"][station]["tiers"]
    focus = tier if tier != "safe" else "watch"  # which probability and evidence to describe
    crops = list(STATIONS[station].crops)
    advisory, spoken = {}, {}
    for lang in LANGUAGES:
        out = compose(deps.templates[lang], station, crops, tier, forecast, evidence[focus],
                      thresholds[focus], forecast["probabilities"][focus], target.strftime("%d/%m/%Y"))
        advisory[lang], spoken[lang] = out["text"], out["spoken"]
    audio = {lang: synthesize(deps, lang, spoken[lang]) for lang in POLLY_LANGUAGE} if deps.polly else {}
    status = "unavailable" if any(v is None for v in audio.values()) else "ok"
    return _decimal({
        "location": station, "forecast_date": target.isoformat(),
        "issued_at": now.isoformat(), "status": "ok", "crops": crops,
        "median_c": round(forecast["median_c"], 2),
        "interval_80_c": [round(v, 2) for v in forecast["interval_80_c"]],
        "interval_90_c": [round(v, 2) for v in forecast["interval_90_c"]],
        "probabilities": {k: round(v, 4) for k, v in forecast["probabilities"].items()},
        "warned_tiers": forecast["warned"], "warned_tier": tier,
        "warned_tier_name": TIER_NAMES.get(tier, "Safe"),
        "evidence": {t: {k: e[k] for k in ("label", "summary", "spells", "spells_caught",
                                           "false_alarm_spells", "winters_with_spells")}
                     for t, e in evidence.items()},
        "advisory": advisory, "audio": {k: v for k, v in audio.items() if v},
        "audio_status": status, "caveat": CAVEAT_EN, "translation_note": TRANSLATION_NOTE,
        "model_version": f"{meta['family']}/{meta['config']}",
        "expires_at": int((now + timedelta(days=TTL_DAYS)).timestamp()),
    })


def mark_stale(deps: Deps, station: str, reason: str, now: datetime) -> bool:
    """Flag the latest stored item as stale. Never creates or changes forecast values."""
    from boto3.dynamodb.conditions import Key
    latest = deps.table.query(KeyConditionExpression=Key("location").eq(station),
                              ScanIndexForward=False, Limit=1).get("Items", [])
    if not latest:
        return False
    deps.table.update_item(
        Key={"location": station, "forecast_date": latest[0]["forecast_date"]},
        UpdateExpression="SET #s = :s, stale_reason = :r, last_attempt_at = :t",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "stale", ":r": reason[:300], ":t": now.isoformat()})
    return True


def alert(deps: Deps, station: str, item: dict) -> None:
    probability = item["probabilities"][item["warned_tier"]]
    name = deps.templates["en"]["stations"][station]
    message = (f"{item['warned_tier_name']} at {name} for the morning of {item['forecast_date']}.\n"
               f"Forecast minimum air temperature {item['median_c']} C "
               f"(80% range {item['interval_80_c'][0]} to {item['interval_80_c'][1]} C); "
               f"chance of this tier: {display_percent(float(probability))}%.\n\n"
               f"{item['advisory']['en']}")
    deps.sns.publish(TopicArn=deps.topic_arn, Subject=f"Aagahi: {item['warned_tier_name']} at {name}"[:100],
                     Message=message)


def run(deps: Deps, now: datetime = None, force: bool = False) -> dict:
    now = now or datetime.now(timezone.utc)
    issue_day = (now + IST_OFFSET).date()
    target = issue_day + timedelta(days=1)
    stations = deployed_stations()
    outcome = {"issue_day": issue_day.isoformat(), "target_date": target.isoformat(), "stations": {}}

    try:
        runs, era5 = fetch_live(stations, issue_day, deps.fetch)
    except Exception as error:
        for station in stations:
            outcome["stations"][station] = {"result": "failed", "reason": f"fetch: {error}",
                                            "marked_stale": mark_stale(deps, station, f"fetch: {error}", now)}
        outcome["failed"] = len(stations)
        return outcome

    rows, ready = [], []
    for station in stations:
        try:
            if not same_grid(runs[station], deps.grid[station]):
                raise MissingInputs("forecast grid cell differs from the one the model was trained on")
            rows.append(build_row(station, target, runs[station], era5[station]))
            ready.append(station)
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"
            outcome["stations"][station] = {"result": "failed", "reason": reason,
                                            "marked_stale": mark_stale(deps, station, reason, now)}

    forecasts = deps.model.forecast(rows) if rows else []
    for station, forecast in zip(ready, forecasts):
        try:
            item = make_item(deps, station, target, forecast, now)
            kwargs = {"Item": item, "ReturnValues": "ALL_OLD"}
            if not force:
                kwargs.update(ConditionExpression="attribute_not_exists(#l) OR #s <> :ok",
                              ExpressionAttributeNames={"#l": "location", "#s": "status"},
                              ExpressionAttributeValues={":ok": "ok"})
            try:
                old = deps.table.put_item(**kwargs).get("Attributes")
            except Exception as error:
                if "ConditionalCheckFailed" in str(error):
                    outcome["stations"][station] = {"result": "already_issued"}
                    continue
                raise
            fresh = old is None or old.get("warned_tier") != item["warned_tier"]
            if item["warned_tier"] != "safe" and fresh and deps.sns is not None:
                alert(deps, station, item)
            outcome["stations"][station] = {
                "result": "written", "warned_tier": item["warned_tier"], "median_c": float(item["median_c"]),
                "audio_status": item["audio_status"], "alerted": item["warned_tier"] != "safe" and fresh}
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"
            log.exception("station %s failed", station)
            outcome["stations"][station] = {"result": "failed", "reason": reason,
                                            "marked_stale": mark_stale(deps, station, reason, now)}
    outcome["failed"] = sum(1 for s in outcome["stations"].values() if s["result"] == "failed")
    return outcome
