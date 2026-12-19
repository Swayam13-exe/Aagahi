/* Pure helpers for the Aagahi app. No DOM access, so node can test them. */
(function (root, factory) {
  if (typeof module !== "undefined" && module.exports) module.exports = factory();
  else root.Lib = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Tier order, shapes and colours. Colours were checked for colour-blind separation with the
  // dataviz validator (light surfaces #FFFFFF and #EEF2F8). They fail on the dark hero sky, so they
  // are only ever drawn on white (cards, badges, white map discs). Colour is never the only signal:
  // every tier is always shown with its printed name and a shape glyph.
  var TIERS = ["safe", "watch", "frost_possible", "frost_likely"];
  var TIER_STYLE = {
    safe:           { glyph: "\u25CF", color: "#2C6FAF", shape: "circle" },
    watch:          { glyph: "\u25B2", color: "#E0A800", shape: "triangle" },
    frost_possible: { glyph: "\u25C6", color: "#C8501A", shape: "diamond" },
    frost_likely:   { glyph: "\u25A0", color: "#8A44B0", shape: "square" }
  };
  var TRIGGER_TIERS = [["watch", 6], ["frost_possible", 4], ["frost_likely", 2]];
  var STATIONS = ["churu", "bikaner", "jaisalmer", "jodhpur", "barmer", "deesa"];
  var WARM_NOTE_STATIONS = ["churu", "deesa"];

  // What to show for a forecast response. A stale or missing forecast must never be shown as fresh.
  function viewState(item, httpStatus) {
    if (httpStatus === 404 || !item || item.error) return "missing";
    if (item.status === "stale") return "stale";
    if (item.freshness === "current" || item.freshness === "past") return item.freshness;
    return "stale"; // "stale", or no freshness field: never assume fresh
  }

  // The tier whose evidence we describe: the warned tier, or Watch on a Safe night.
  function evidenceTier(item) {
    return item.warned_tier && item.warned_tier !== "safe" ? item.warned_tier : "watch";
  }

  // The one way a probability becomes a percentage. The warning trigger is 30%, so the number must never
  // contradict the warning: below 0.30 shows at most 29%, 0.30 or more shows at least 30%.
  var TRIGGER = 0.30;
  function pct(p) {
    var r = Math.round(100 * p);
    return p < TRIGGER ? Math.min(r, 29) : Math.max(r, 30);
  }

  function fmtTemp(x) { return (Math.round(x * 10) / 10).toFixed(1).replace("-", "\u2212"); }

  // "2026-12-19" -> "19 Dec"
  function fmtDate(isoDate, months) {
    var p = isoDate.split("-");
    return parseInt(p[2], 10) + " " + (months[parseInt(p[1], 10) - 1] || p[1]);
  }

  // UTC ISO time -> "18 Dec, 16:13 IST"
  function fmtIssued(isoUtc, months) {
    var d = new Date(new Date(isoUtc).getTime() + 5.5 * 3600 * 1000);
    var hh = ("0" + d.getUTCHours()).slice(-2), mm = ("0" + d.getUTCMinutes()).slice(-2);
    return d.getUTCDate() + " " + months[d.getUTCMonth()] + ", " + hh + ":" + mm + " IST";
  }

  // Position on the fixed temperature scale, as a percentage of the width.
  var SCALE = { min: -6, max: 16 };
  function scalePct(t) {
    var v = (Math.min(SCALE.max, Math.max(SCALE.min, t)) - SCALE.min) / (SCALE.max - SCALE.min);
    return Math.round(v * 1000) / 10;
  }

  // Fill {name} placeholders in a UI string.
  function fill(text, values) {
    return String(text).replace(/\{(\w+)\}/g, function (m, k) { return k in values ? values[k] : m; });
  }

  // One compact line about how well a warning was tested, built from the real counts.
  // With tierName (a Safe night, where the evidence is about the Watch level), the sentence names the level.
  function evidenceSentence(ev, station, t, tierName) {
    if (tierName) return fill(t("evidence_named_" + ev.label), { tier: tierName, station: station, caught: ev.spells_caught,
                                                               spells: ev.spells, false_alarms: ev.false_alarm_spells });
    if (ev.label === "untested") return fill(t("evidence_compact_untested"), { station: station });
    return fill(t("evidence_compact"), { label: t("label_" + ev.label), station: station, caught: ev.spells_caught,
                                       spells: ev.spells, false_alarms: ev.false_alarm_spells });
  }

  // Which tiers a probability reaches the warning trigger for.
  function reached(probabilities, trigger) {
    return TRIGGER_TIERS.filter(function (x) { return probabilities[x[0]] >= trigger; })
      .map(function (x) { return x[0]; });
  }

  // Count replay outcomes per tier as published in /replay (kept as given, nothing re-chosen).
  function outcomeWord(outcome) {
    return { "hit": "hit", "miss": "miss", "false alarm": "false_alarm",
             "correct no-warning": "correct_none" }[outcome] || outcome;
  }

  var TIER_OF_NAME = { "Watch": "watch", "Frost possible": "frost_possible", "Frost likely": "frost_likely" };

  // Replay nights in date order (published order is kept for ties), nothing dropped or re-chosen.
  function sortNights(nights) {
    return nights.map(function (n, i) { return { n: n, i: i }; }).sort(function (a, b) {
      return a.n.target_date < b.n.target_date ? -1 : a.n.target_date > b.n.target_date ? 1 : a.i - b.i;
    }).map(function (x) { return x.n; });
  }
  function findNight(nights, station, date) {
    return nights.filter(function (n) { return n.station === station && n.target_date === date; })[0] || null;
  }
  // "2023-01-14" -> "14/01/23" for chart labels
  function shortDate(iso) { var p = iso.split("-"); return p[2] + "/" + p[1] + "/" + p[0].slice(2); }

  // Schematic map: an equirectangular projection of the stations' own latitude and longitude,
  // corrected by cos(latitude) so distances look right. No borders or tiles: positions only.
  // stations: [{id, latitude, longitude}]. Returns {w, h, points{id:{x,y}}, grid{lats,lons}, x(lon), y(lat), kmPerUnit}.
  // Schematic projection (equal scale in both directions, so the scale bar is true). With `aspect` (height / width of
  // the space available) the extent is widened on one axis, centred, so the stations fill that space.
  function mapLayout(stations, width, pad, aspect) {
    var lats = stations.map(function (s) { return s.latitude; }), lons = stations.map(function (s) { return s.longitude; });
    var la0 = Math.min.apply(null, lats) - pad, la1 = Math.max.apply(null, lats) + pad;
    var lo0 = Math.min.apply(null, lons) - pad, lo1 = Math.max.apply(null, lons) + pad;
    var k = Math.cos(((la0 + la1) / 2) * Math.PI / 180);
    var unit = width / ((lo1 - lo0) * k); // pixels per degree of latitude
    var height = Math.round((la1 - la0) * unit);
    if (aspect) {
      height = Math.round(width * aspect);
      unit = Math.min(width / ((lo1 - lo0) * k), height / (la1 - la0));
      var dLo = width / (k * unit) - (lo1 - lo0), dLa = height / unit - (la1 - la0);
      lo0 -= dLo / 2; lo1 += dLo / 2; la0 -= dLa / 2; la1 += dLa / 2;
    }
    var x = function (lon) { return Math.round((lon - lo0) * k * unit * 10) / 10; };
    var y = function (lat) { return Math.round((la1 - lat) * unit * 10) / 10; };
    var points = {};
    stations.forEach(function (s) { points[s.id] = { x: x(s.longitude), y: y(s.latitude) }; });
    var grid = { lats: [], lons: [] };
    for (var a = Math.ceil(la0); a <= Math.floor(la1); a++) grid.lats.push(a);
    for (var o = Math.ceil(lo0); o <= Math.floor(lo1); o++) grid.lons.push(o);
    return { w: width, h: height, points: points, grid: grid, x: x, y: y, pxPerKm: unit / 111.2 };
  }

  // A replay night as the fields the Tonight summary card reads. Only what the replay row really holds:
  // the median, the 80% range, the per-level probabilities and the tiers warned. The tier shown is the highest warned.
  function replayItem(n) {
    var warned = (n.forecast.warned_tiers || []).map(function (x) { return TIER_OF_NAME[x]; }).filter(Boolean);
    var tier = warned.length ? warned.reduce(function (a, b) { return TIERS.indexOf(b) > TIERS.indexOf(a) ? b : a; }) : "safe";
    return { warned_tier: tier, median_c: n.forecast.median_c, interval_80_c: n.forecast.interval_80_c, probabilities: n.forecast.probabilities };
  }

  // Per level facts for one replay night, from the row only: was it warned (and the shared percentage), and did it
  // happen (observed lowest temperature at or below the level's threshold).
  function levelFacts(n) {
    return TRIGGER_TIERS.map(function (x) {
      var name = Object.keys(TIER_OF_NAME).filter(function (k) { return TIER_OF_NAME[k] === x[0]; })[0];
      var word = outcomeWord(n.outcome[name]);
      return { tier: x[0], threshold: x[1], word: word, warned: word === "hit" || word === "false_alarm",
               happened: word === "hit" || word === "miss", pct: pct(n.forecast.probabilities[x[0]]), observed: n.observed_min_c };
    });
  }

  // What a map marker shows. Only a current forecast gets a tier colour and shape;
  // stale, missing and not-yet-loaded places are drawn grey and say so.
  function mapMarker(entry) {
    if (!entry) return { kind: "loading" };
    var v = viewState(entry.item, entry.status);
    if (v !== "current") return { kind: v };
    return { kind: "tier", tier: entry.item.warned_tier };
  }

  // Numbers for the Accuracy screen's "What it does well" tiles, read from /metrics (held-out winters,
  // all six deployed places, warning at the product trigger). Nothing is typed in.
  function strengths(metrics) {
    var b = metrics.primary.leave_one_winter_out.all_deployed, m = b.model, bc = b.bias_corrected, raw = b.raw_jma;
    var tiers = TRIGGER_TIERS.map(function (x) { return x[0]; });
    return {
      mae: { model: m.mae_c, bias: bc.mae_c, raw: raw.mae_c },
      brier: tiers.map(function (k) { return { tier: k, model: m.tiers[k].brier, bias: bc.tiers[k].brier }; }),
      // One level at a time: the counts are never added across levels.
      levels: tiers.map(function (k) {
        return { tier: k, spells: m.tiers[k].spells, caught: { model: m.tiers[k].spells_caught, bias: bc.tiers[k].spells_caught },
                 falseAlarms: { model: m.tiers[k].false_alarm_spells, bias: bc.tiers[k].false_alarm_spells } };
      })
    };
  }

  return { levelFacts: levelFacts, replayItem: replayItem, strengths: strengths, mapLayout: mapLayout, mapMarker: mapMarker, TIER_OF_NAME: TIER_OF_NAME, sortNights: sortNights, findNight: findNight, shortDate: shortDate, TIERS: TIERS, TIER_STYLE: TIER_STYLE, TRIGGER_TIERS: TRIGGER_TIERS, STATIONS: STATIONS,
           WARM_NOTE_STATIONS: WARM_NOTE_STATIONS, SCALE: SCALE, viewState: viewState,
           evidenceTier: evidenceTier, pct: pct, fmtTemp: fmtTemp, fmtDate: fmtDate, fmtIssued: fmtIssued,
           scalePct: scalePct, fill: fill, evidenceSentence: evidenceSentence, reached: reached,
           outcomeWord: outcomeWord };
});
