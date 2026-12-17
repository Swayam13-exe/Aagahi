"""Open-Meteo client: caches every response in data/raw and stays under the free limits."""

import gzip
import json
import time

import requests

from aagahi.config import RAW_DIR

# Free tier is 600/minute, 5,000/hour, 10,000/day. We stop a little short of each.
LIMITS = {60: 500, 3600: 4500}  # rolling windows, in seconds
DAILY_LIMIT = 9500  # resets at 00:00 UTC
DAY = 86400
CALL_LOG = RAW_DIR / "_call_log.json"


def call_weight(n_variables: int, n_days: int) -> float:
    """How many "API calls" Open-Meteo counts a request as."""
    return max(1.0, n_variables / 10) * max(1.0, n_days / 14)


def _read_log() -> list:
    if not CALL_LOG.exists():
        return []
    cutoff = time.time() - DAY
    return [entry for entry in json.loads(CALL_LOG.read_text()) if entry[0] > cutoff]


def _wait_for_room(weight: float) -> None:
    """Sleep until a request of this weight fits in every window, then record it."""
    while True:
        log, now, delay = _read_log(), time.time(), 0.0
        midnight = now - now % DAY  # Unix time counts from a UTC midnight
        if sum(used for stamp, used in log if stamp >= midnight) + weight > DAILY_LIMIT:
            raise RuntimeError(f"Daily Open-Meteo limit reached; resets in {(midnight + DAY - now) / 3600:.1f} h")
        for window, cap in LIMITS.items():
            inside = sorted(e for e in log if e[0] > now - window)
            excess = sum(w for _, w in inside) + weight - cap
            for stamp, used in inside:
                if excess <= 0:
                    break
                excess -= used
                delay = max(delay, stamp + window - now)
        if delay <= 0:
            break
        print(f"rate limit: waiting {delay:.0f} s", flush=True)
        time.sleep(delay + 1)
    CALL_LOG.parent.mkdir(parents=True, exist_ok=True)
    CALL_LOG.write_text(json.dumps(log + [[time.time(), weight]]))


def read_cache(path) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return json.load(handle)


def fetch(url: str, params: dict, path, weight: float = 1.0, attempts: int = 5) -> dict:
    """Return the cached response at `path`, downloading it first if needed."""
    if path.exists():
        return read_cache(path)
    for attempt in range(1, attempts + 1):
        _wait_for_room(weight)
        try:
            response = requests.get(url, params=params, timeout=120)
        except requests.RequestException:
            if attempt == attempts:
                raise
            time.sleep(5 * attempt)
            continue
        if response.status_code == 200:
            break
        retryable = response.status_code == 429 or response.status_code >= 500
        if not retryable or attempt == attempts:
            raise RuntimeError(f"{response.status_code} from {url}: {response.text[:200]}")
        time.sleep(65 if response.status_code == 429 else 5 * attempt)
    payload = response.json()
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    with gzip.open(partial, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle)
    partial.replace(path)
    return payload
