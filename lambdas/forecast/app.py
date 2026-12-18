"""Lambda entry point for the nightly forecast (EventBridge Scheduler, 18:00 IST)."""

import json
import logging
import os
from pathlib import Path

import boto3

from aagahi.live.advisory import load_templates
from aagahi.live.openmeteo import get_json
from aagahi.live.pipeline import Deps, run
from aagahi.model.serve import SavedModel

logging.getLogger().setLevel(logging.INFO)
ARTIFACTS = Path(os.environ.get("AAGAHI_ARTIFACTS", "/var/task/artifacts"))
_deps = None


def deps() -> Deps:
    global _deps
    if _deps is None:
        _deps = Deps(
            table=boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"]),
            model=SavedModel(ARTIFACTS / "model"),
            grid=json.loads((ARTIFACTS / "model" / "grid.json").read_text(encoding="utf-8")),
            evidence=json.loads((ARTIFACTS / "evidence_labels.json").read_text(encoding="utf-8")),
            templates=load_templates(ARTIFACTS / "advisories"),
            fetch=get_json, polly=boto3.client("polly"), s3=boto3.client("s3"),
            sns=boto3.client("sns"), audio_bucket=os.environ["AUDIO_BUCKET"],
            topic_arn=os.environ["TOPIC_ARN"])
    return _deps


def handler(event, context):
    result = run(deps(), force=bool((event or {}).get("force")))
    print(json.dumps(result, default=str))
    if result["failed"]:  # makes the failure visible and lets Scheduler retry; good items stay written
        raise RuntimeError(f"{result['failed']} station(s) failed: {json.dumps(result, default=str)}")
    return result
