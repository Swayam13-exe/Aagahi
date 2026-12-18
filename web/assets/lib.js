/* Pure helpers for the Aagahi app. No DOM access, so node can test them. */
(function (root, factory) {
  if (typeof module !== "undefined" && module.exports) module.exports = factory();
  else root.Lib = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Tier order, shapes and colours. Colours were checked for colour-blind separation with the
  // dataviz validator (light surface #F6F2E8). Colour is never the only signal: every tier is
  // always shown with its printed name and a shape glyph.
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
    if (item.status === "stale" || item.freshness !== "current") return "stale";
    return "current";
  }

  // The tier whose evidence we describe: the warned tier, or Watch on a Safe night.
  function evidenceTier(item) {
    return item.warned_tier && item.warned_tier !== "safe" ? item.warned_tier : "watch";
  }

  function pct(p) { return Math.round(100 * p); }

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
  function evidenceSentence(ev, station, t) {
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

  return { TIER_OF_NAME: TIER_OF_NAME, sortNights: sortNights, findNight: findNight, shortDate: shortDate, TIERS: TIERS, TIER_STYLE: TIER_STYLE, TRIGGER_TIERS: TRIGGER_TIERS, STATIONS: STATIONS,
           WARM_NOTE_STATIONS: WARM_NOTE_STATIONS, SCALE: SCALE, viewState: viewState,
           evidenceTier: evidenceTier, pct: pct, fmtTemp: fmtTemp, fmtDate: fmtDate, fmtIssued: fmtIssued,
           scalePct: scalePct, fill: fill, evidenceSentence: evidenceSentence, reached: reached,
           outcomeWord: outcomeWord };
});
