"""The API Lambda: routes, static files, audio redirect and freshness. No AWS needed."""

import base64
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from serve_fixtures import FakeTable

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")
os.environ.update(TABLE_NAME="t", AUDIO_BUCKET="bucket")


@pytest.fixture()
def api(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("aagahi_api", ROOT / "lambdas" / "api" / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = ROOT / "data" / "artifacts"
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<h1>Aagahi</h1>", encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (web / "assets" / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    monkeypatch.setattr(module, "WEB", web)
    monkeypatch.setattr(module, "DATA", data)
    monkeypatch.setattr(module, "_load", lambda n: __import__("json").loads(
        (data / n if n != "stations.json" else tmp_path / "stations.json").read_text(encoding="utf-8")))
    (tmp_path / "stations.json").write_text('{"churu": {"latitude": 28.25, "longitude": 74.9, "crops": ["mustard"]}}')
    module._table = FakeTable()
    return module


def call(api, path, **extra):
    return api.handler({"rawPath": path, **extra}, None)


def test_index_and_assets_have_types_and_cache_headers(api):
    index = call(api, "/")
    assert index["statusCode"] == 200 and index["headers"]["content-type"].startswith("text/html")
    assert "max-age" in index["headers"]["cache-control"] and "<h1>" in index["body"]
    script = call(api, "/assets/app.js")
    assert script["headers"]["content-type"].startswith(("text/javascript", "application/javascript"))
    assert not script.get("isBase64Encoded")


def test_binary_files_are_base64(api):
    png = call(api, "/assets/logo.png")
    assert png["headers"]["content-type"] == "image/png" and png["isBase64Encoded"]
    assert base64.b64decode(png["body"]) == b"\x89PNG\r\n\x1a\n\x00\xff"


@pytest.mark.parametrize("path", ["/assets/../secret.txt", "/assets/%2e%2e/secret.txt", "/assets/nope.css"])
def test_no_path_traversal_or_missing_files(api, path):
    assert call(api, path)["statusCode"] == 404


def test_config_uses_the_request_origin(api):
    out = call(api, "/config.json", requestContext={"domainName": "abc.execute-api.ap-south-1.amazonaws.com"})
    assert '"apiBaseUrl": "https://abc.execute-api.ap-south-1.amazonaws.com"' in out["body"]


def test_audio_redirects_to_short_lived_presigned_url(api, monkeypatch):
    seen = {}

    class Client:
        def generate_presigned_url(self, op, Params, ExpiresIn):
            seen.update(op=op, Params=Params, ExpiresIn=ExpiresIn)
            return "https://bucket.s3.ap-south-1.amazonaws.com/signed"
    monkeypatch.setattr(api, "_s3", Client())
    name = "a" * 64 + ".mp3"
    out = call(api, f"/audio/{name}", pathParameters={"file": name})
    assert out["statusCode"] == 302 and out["headers"]["location"].endswith("/signed")
    assert seen["ExpiresIn"] == 900 and seen["Params"] == {"Bucket": "bucket", "Key": f"audio/{name}"}
    for bad in ("../x.mp3", "short.mp3", "A" * 64 + ".mp3", "a" * 64 + ".wav"):
        assert call(api, f"/audio/{bad}", pathParameters={"file": bad})["statusCode"] == 404


def test_forecast_reports_stale_and_unknown(api):
    assert call(api, "/forecast/atlantis", pathParameters={"station": "atlantis"})["statusCode"] == 404
    assert call(api, "/forecast/churu", pathParameters={"station": "churu"})["statusCode"] == 404
    api.table().items[("churu", "2020-01-01")] = {
        "location": "churu", "forecast_date": "2020-01-01", "status": "ok", "issued_at": "x",
        "audio": {"hi": "audio/h.mp3"}}
    body = __import__("json").loads(call(api, "/forecast/churu", pathParameters={"station": "churu"})["body"])
    assert body["freshness"] == "stale" and body["audio_urls"] == {"hi": "/audio/h.mp3"}
    assert "Open-Meteo" in body["credits"]


def test_expected_target_follows_the_18_ist_issue():
    spec = importlib.util.spec_from_file_location("aagahi_api2", ROOT / "lambdas" / "api" / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    at = lambda h, m: module.expected_target(datetime(2026, 12, 18, h, m, tzinfo=timezone.utc)).isoformat()  # noqa: E731
    assert at(12, 0) == "2026-12-18"  # 17:30 IST: the forecast issued last evening is current
    assert at(12, 59) == "2026-12-18"  # 18:29 IST: 30 minutes of grace after the issue time
    assert at(13, 1) == "2026-12-19"  # 18:31 IST: tonight's forecast is now expected


def _body(response):
    import gzip
    import json
    raw = base64.b64decode(response["body"]) if response.get("isBase64Encoded") else response["body"].encode()
    if response["headers"].get("content-encoding") == "gzip":
        raw = gzip.decompress(raw)
    return json.loads(raw) if response["headers"]["content-type"].startswith("application/json") else raw


def test_json_routes_work_with_and_without_gzip(api):
    plain = call(api, "/metrics")
    packed = call(api, "/metrics", headers={"accept-encoding": "gzip, deflate, br"})
    assert not plain.get("isBase64Encoded") and "content-encoding" not in plain["headers"]
    assert packed["isBase64Encoded"] and packed["headers"]["content-encoding"] == "gzip"
    assert packed["headers"]["content-type"] == "application/json"
    assert len(packed["body"]) < len(plain["body"]) / 3
    assert _body(packed) == _body(plain)  # identical content either way
    assert plain["headers"]["vary"] == packed["headers"]["vary"] == "accept-encoding"


def test_small_or_binary_or_redirect_responses_are_not_compressed(api, monkeypatch):
    accept = {"headers": {"accept-encoding": "gzip"}}
    assert not call(api, "/", **accept).get("isBase64Encoded")  # tiny page
    png = call(api, "/assets/logo.png", **accept)
    assert png["isBase64Encoded"] and "content-encoding" not in png["headers"]
    assert call(api, "/forecast/atlantis", pathParameters={"station": "atlantis"}, **accept)["statusCode"] == 404


def test_big_script_is_gzipped_and_cached_by_kind(api):
    (api.WEB / "assets" / "lib.js").write_text("var x = 1;\n" * 400, encoding="utf-8")
    (api.WEB / "assets" / "chart.umd.min.js").write_text("var y = 2;\n" * 400, encoding="utf-8")
    own = call(api, "/assets/lib.js", headers={"accept-encoding": "gzip"})
    vendored = call(api, "/assets/chart.umd.min.js", headers={"accept-encoding": "gzip"})
    assert own["headers"]["content-encoding"] == "gzip" and _body(own).startswith(b"var x")
    assert own["headers"]["cache-control"] == "public, max-age=300"
    assert vendored["headers"]["cache-control"] == "public, max-age=86400"
    assert own["headers"]["content-type"].startswith(("text/javascript", "application/javascript"))


def _module():
    spec = importlib.util.spec_from_file_location("aagahi_api3", ROOT / "lambdas" / "api" / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _ist(day, h, m=0):
    from datetime import timedelta
    return datetime(2026, 12, day, h, m, tzinfo=timezone(timedelta(hours=5, minutes=30)))


def test_four_freshness_states_across_the_day():
    module = _module()
    item = {"location": "churu", "forecast_date": "2026-12-20", "status": "ok"}
    cases = [(_ist(19, 20, 0), "current"),   # evening before
             (_ist(20, 2, 0), "current"),
             (_ist(20, 8, 59), "current"),
             (_ist(20, 9, 0), "past"),       # the morning it was for is over; expected gap
             (_ist(20, 14, 0), "past"),
             (_ist(20, 18, 29), "past"),     # tonight's run is not yet due
             (_ist(20, 18, 31), "stale")]    # run missed: no item for the 21st
    for when, want in cases:
        assert module.freshness(item, when) == want, when


def test_missing_and_stored_stale_items_are_never_current_or_past():
    module = _module()
    assert module.freshness(None, _ist(20, 2, 0)) == "none"
    assert module.freshness(None, _ist(20, 14, 0)) == "none"
    item = {"location": "churu", "forecast_date": "2026-12-20", "status": "stale"}
    for when in (_ist(19, 20, 0), _ist(20, 2, 0), _ist(20, 14, 0)):
        assert module.freshness(item, when) == "stale"


def test_notes_say_what_each_state_means():
    module = _module()
    item = {"forecast_date": "2026-12-19"}
    past = module.freshness_note(item, "past")
    assert "morning of 19 December" in past and "18:00 IST" in past
    assert "did not complete" in module.freshness_note(item, "stale")
    assert module.freshness_note(item, "current") is None and module.freshness_note(None, "none") is None


def test_health_is_ok_for_current_and_past_but_degraded_for_stale_or_none(monkeypatch):
    module = _module()
    monkeypatch.setattr(module, "_load", lambda name: {"churu": {}, "bikaner": {}})
    real = module.freshness

    def run(items, now):
        monkeypatch.setattr(module, "latest", lambda st: items[st])
        monkeypatch.setattr(module, "freshness", lambda it, n=None: real(it, now))
        return json.loads(module.health()["body"])["status"]
    ok = {"forecast_date": "2026-12-20", "issued_at": "x", "status": "ok"}
    both = {"churu": ok, "bikaner": ok}
    assert run(both, _ist(20, 10, 0)) == "ok"           # past: expected
    assert run(both, _ist(20, 3, 0)) == "ok"            # current
    assert run(both, _ist(20, 18, 31)) == "degraded"    # stale: run missed
    assert run({"churu": ok, "bikaner": None}, _ist(20, 10, 0)) == "degraded"
