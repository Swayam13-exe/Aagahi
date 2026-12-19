import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const Lib = require("../../web/assets/lib.js");
const S = require("../../web/assets/strings.js");
const tpl = (lang) => JSON.parse(readFileSync(new URL(`../../data/advisories/templates_${lang}.json`, import.meta.url), "utf8"));
const t = (lang) => (k) => (S[lang][k] !== undefined ? S[lang][k] : S.en[k]);

test("every month has an explicit full name in en, hi and gu", () => {
  for (const lang of ["en", "hi", "gu"]) {
    const m = S[lang].months;
    assert.equal(m.length, 12, lang);
    assert.equal(new Set(m).size, 12, `${lang} months must be distinct`);
  }
  // spot checks, written out in full so an abbreviation cannot slip in
  assert.equal(S.hi.months[11], "दिसंबर");
  assert.equal(S.gu.months[11], "ડિસેમ્બર");
  assert.equal(S.en.months[11], "December");
  for (const lang of ["hi", "gu"]) for (const name of S[lang].months) assert.notEqual(name, "दिन", `${lang}: 'day' is not a month`);
});

test("dates are formatted with the right month in all three languages", () => {
  assert.equal(Lib.fmtDate("2026-12-19", S.en.months), "19 December");
  assert.equal(Lib.fmtDate("2026-12-19", S.hi.months), "19 दिसंबर");
  assert.equal(Lib.fmtDate("2026-12-19", S.gu.months), "19 ડિસેમ્બર");
  assert.equal(Lib.fmtDate("2023-01-04", S.hi.months), "4 जनवरी");
  assert.equal(Lib.fmtDate("2024-06-30", S.gu.months), "30 જૂન");
});

test("issue time is shown in IST", () => {
  // 10:43 UTC = 16:13 IST
  assert.equal(Lib.fmtIssued("2026-12-18T10:43:39.881167+00:00", S.hi.months), "18 दिसंबर, 16:13 IST");
  // 19:00 UTC on 31 Dec is already 1 January in India
  assert.equal(Lib.fmtIssued("2026-12-31T19:00:00+00:00", S.en.months), "1 January, 00:30 IST");
});

test("short action sentences equal the advisory template text, in every language", () => {
  for (const lang of ["en", "hi", "gu"]) {
    for (const tier of ["safe", "watch", "frost_possible", "frost_likely"]) {
      assert.equal(S[lang][`action_${tier}`], tpl(lang).body[tier], `${lang} ${tier}`);
    }
  }
});

test("a stale or missing forecast is never treated as current", () => {
  assert.equal(Lib.viewState({ status: "ok", freshness: "current" }, 200), "current");
  assert.equal(Lib.viewState({ status: "stale", freshness: "current" }, 200), "stale");
  assert.equal(Lib.viewState({ status: "ok", freshness: "stale" }, 200), "stale");
  assert.equal(Lib.viewState({ status: "ok", freshness: "past" }, 200), "past");
  assert.equal(Lib.viewState({ status: "stale", freshness: "past" }, 200), "stale");
  assert.equal(Lib.viewState({ status: "ok" }, 200), "stale"); // no freshness field: do not assume fresh
  assert.equal(Lib.viewState({ error: "no forecast issued yet" }, 404), "missing");
  assert.equal(Lib.viewState(null, 200), "missing");
});

test("every tier has its own glyph and colour, so colour is never the only signal", () => {
  const glyphs = new Set(Lib.TIERS.map((x) => Lib.TIER_STYLE[x].glyph));
  const colours = new Set(Lib.TIERS.map((x) => Lib.TIER_STYLE[x].color));
  assert.equal(glyphs.size, 4);
  assert.equal(colours.size, 4);
  for (const lang of ["en", "hi", "gu"]) for (const tier of Lib.TIERS) assert.ok(t(lang)(`tier_${tier}`), `${lang} ${tier} name`);
});

test("the compact evidence line uses the real counts", () => {
  const ev = { label: "tested", spells: 93, spells_caught: 81, false_alarm_spells: 14, winters_with_spells: 9 };
  assert.equal(Lib.evidenceSentence(ev, "Churu", t("en")),
    "Tested at Churu: caught 81 of 93 cold spells; 14 false-alarm spells.");
  const hi = Lib.evidenceSentence(ev, "चूरू", t("hi"));
  for (const n of ["93", "81", "14", "चूरू"]) assert.ok(hi.includes(n), n);
  const none = { label: "untested", spells: 0, spells_caught: 0, false_alarm_spells: 0, winters_with_spells: 0 };
  assert.ok(Lib.evidenceSentence(none, "Jodhpur", t("en")).startsWith("Untested at Jodhpur"));
});

test("the temperature scale and helpers behave", () => {
  assert.equal(Lib.scalePct(-6), 0);
  assert.equal(Lib.scalePct(16), 100);
  assert.equal(Lib.scalePct(99), 100);
  assert.equal(Lib.fmtTemp(-0.7), "\u22120.7");
  assert.equal(Lib.fmtTemp(4.66), "4.7");
  assert.equal(Lib.pct(0.7066), 71);
  assert.deepEqual(Lib.reached({ watch: 0.71, frost_possible: 0.294, frost_likely: 0 }, 0.3), ["watch"]);
});

test("Hindi and Gujarati cover every English key with the same {placeholders}", () => {
  const holes = (v) => (String(v).match(/\{\w+\}/g) || []).sort().join();
  for (const lang of ["hi", "gu"]) {
    const missing = Object.keys(S.en).filter((k) => S[lang][k] === undefined && k !== "app_name"); // the brand name is Latin in every language
    assert.deepEqual(missing, [], `${lang} is missing keys`);
    for (const k of Object.keys(S.en)) {
      if (S[lang][k] !== undefined && typeof S.en[k] === "string") assert.equal(holes(S[lang][k]), holes(S.en[k]), `${lang}.${k} placeholders differ from English`);
    }
  }
});

test("the bundled seed snapshot has the shapes the app reads and is marked as sample data", async () => {
  const fs = await import("node:fs");
  const seed = JSON.parse(fs.readFileSync(new URL("../../web/assets/seed.json", import.meta.url), "utf-8"));
  assert.equal(seed.sample, true);
  assert.ok(seed.generated_at);
  for (const id of Lib.STATIONS) {
    const item = seed.forecasts[id];
    assert.ok(item && item.warned_tier && item.advisory && item.evidence && item.probabilities, `forecast ${id}`);
    for (const lang of ["en", "hi", "gu"]) assert.ok(item.advisory[lang], `${id} advisory ${lang}`);
  }
  assert.equal(seed.replay.nights.length, 10);
  assert.equal(seed.locations.stations.length, 6);
  for (const ev of ["leave_one_winter_out", "final_test"]) for (const scope of ["all_deployed", "without_churu_bikaner"])
    for (const m of ["model", "bias_corrected", "raw_jma"]) assert.ok(seed.metrics.primary[ev][scope][m].tiers.watch.brier !== undefined);
  assert.ok(seed.metrics.tradeoff_descriptive.final_test.watch.model["0.30"]);
});

test("the schematic map keeps real geography: east is right, north is up, all places inside", async () => {
  const fs = await import("node:fs");
  const seed = JSON.parse(fs.readFileSync(new URL("../../web/assets/seed.json", import.meta.url), "utf-8"));
  const lay = Lib.mapLayout(seed.locations.stations, 380, 0.45);
  const p = lay.points;
  assert.ok(p.churu.x > p.barmer.x && p.churu.y < p.barmer.y, "Churu is north-east of Barmer");
  assert.ok(p.deesa.y > p.jodhpur.y, "Deesa is south of Jodhpur");
  for (const id of Lib.STATIONS) assert.ok(p[id].x > 0 && p[id].x < lay.w && p[id].y > 0 && p[id].y < lay.h, `${id} inside`);
  assert.ok(Math.abs(lay.pxPerKm * 111.2 - (lay.y(25) - lay.y(26))) < 0.5, "scale bar matches one degree of latitude");
});

test("a map marker shows a tier only for a current forecast", () => {
  const item = { status: "ok", freshness: "current", warned_tier: "watch" };
  assert.deepEqual(Lib.mapMarker({ status: 200, item }), { kind: "tier", tier: "watch" });
  assert.equal(Lib.mapMarker({ status: 200, item: { ...item, status: "stale", freshness: "stale" } }).kind, "stale");
  assert.equal(Lib.mapMarker({ status: 404, item: { error: "none" } }).kind, "missing");
  assert.equal(Lib.mapMarker(undefined).kind, "loading");
  const past = Lib.mapMarker({ status: 200, item: { ...item, freshness: "past" } });
  assert.equal(past.kind, "past");
  assert.equal(past.tier, undefined); // "past" never renders a tier as current
  for (const k of ["stale", "missing", "loading"]) assert.equal(Lib.mapMarker(k === "loading" ? null : { status: k === "missing" ? 404 : 200, item: { status: "stale", freshness: "stale" } }).tier, undefined);
});

test("the 'What it does well' numbers come straight from the metrics", async () => {
  const fs = await import("node:fs");
  const m = JSON.parse(fs.readFileSync(new URL("../../data/artifacts/metrics.json", import.meta.url), "utf-8"));
  const g = Lib.strengths(m), b = m.primary.leave_one_winter_out.all_deployed;
  assert.equal(g.mae.model, b.model.mae_c);
  assert.equal(g.mae.bias, b.bias_corrected.mae_c);
  // per level, one level at a time; no summed field exists
  assert.equal(g.falseAlarms, undefined);
  assert.equal(g.caught, undefined);
  assert.deepEqual(g.levels.map((l) => l.tier), ["watch", "frost_possible", "frost_likely"]);
  for (const l of g.levels) {
    assert.equal(l.caught.model, b.model.tiers[l.tier].spells_caught);
    assert.equal(l.caught.bias, b.bias_corrected.tiers[l.tier].spells_caught);
    assert.equal(l.falseAlarms.model, b.model.tiers[l.tier].false_alarm_spells);
    assert.equal(l.falseAlarms.bias, b.bias_corrected.tiers[l.tier].false_alarm_spells);
  }
  // the values shown on the screen (these equal model_results.md)
  assert.deepEqual(g.levels.map((l) => [l.caught.model, l.caught.bias]), [[110, 118], [45, 52], [24, 30]]);
  assert.deepEqual(g.levels.map((l) => [l.falseAlarms.model, l.falseAlarms.bias]), [[35, 104], [23, 57], [6, 41]]);
  assert.equal(g.brierBetter, undefined); // no "n of 3" summary: one row per level
  assert.equal(g.mae.raw, b.raw_jma.mae_c);
  assert.deepEqual(g.brier.map((r) => r.tier), ["watch", "frost_possible", "frost_likely"]);
  for (const r of g.brier) {
    assert.equal(r.model, b.model.tiers[r.tier].brier);
    assert.equal(r.bias, b.bias_corrected.tiers[r.tier].brier);
  }
});

test("on a Safe night the evidence line names the level, with the real counts, in every language", () => {
  const ev = { label: "tested", spells: 12, spells_caught: 4, false_alarm_spells: 0 };
  assert.equal(Lib.evidenceSentence(ev, "Jodhpur", t("en"), "Watch"),
    "Watch warnings at Jodhpur: tested on 12 cold spells, caught 4; 0 false-alarm spells.");
  for (const lang of ["hi", "gu"]) {
    const s = Lib.evidenceSentence(ev, S[lang].st_jodhpur, t(lang), S[lang].tier_watch);
    for (const part of ["12", "4", "0", S[lang].tier_watch, S[lang].st_jodhpur]) assert.ok(s.includes(part), `${lang}: ${part} in ${s}`);
    assert.ok(!/\{\w+\}/.test(s), `${lang}: no unfilled placeholder`);
  }
  for (const label of ["thin", "untested"]) assert.ok(!/\{\w+\}/.test(Lib.evidenceSentence({ ...ev, label }, "X", t("en"), "Watch")));
});

test("the page head has a static title, icons and share text", async () => {
  const fs = await import("node:fs");
  const html = fs.readFileSync(new URL("../../web/index.html", import.meta.url), "utf-8");
  assert.match(html, /<title>Aagahi \| Cold-night warning for farmers<\/title>/);
  for (const needle of ['rel="icon" href="/assets/favicon.svg"', 'rel="apple-touch-icon" href="/assets/apple-touch-icon.png"', 'property="og:title"', 'property="og:description"'])
    assert.ok(html.includes(needle), needle);
  for (const f of ["favicon.svg", "logo.svg", "apple-touch-icon.png"]) assert.ok(fs.existsSync(new URL("../../web/assets/" + f, import.meta.url)), f);
  const app = fs.readFileSync(new URL("../../web/assets/app.js", import.meta.url), "utf-8");
  assert.ok(!/document\.title\s*=/.test(app), "the app does not change the title");
});

test("a replay night renders as a forecast card from its own row only", () => {
  const seed = JSON.parse(readFileSync(new URL("../../web/assets/seed.json", import.meta.url), "utf8"));
  const n17 = Lib.findNight(seed.replay.nights, "churu", "2023-01-17");
  const item = Lib.replayItem(n17);
  assert.deepEqual(Object.keys(item).sort(), ["interval_80_c", "median_c", "probabilities", "warned_tier"]);
  assert.equal(item.median_c, n17.forecast.median_c);
  assert.deepEqual(item.interval_80_c, n17.forecast.interval_80_c);
  assert.deepEqual(item.probabilities, n17.forecast.probabilities);
  assert.equal(item.warned_tier, "frost_likely"); // all three levels warned: the highest is shown
  // every night: the tier is the highest one it warned, or safe when none; nothing is added
  for (const n of seed.replay.nights) {
    const it = Lib.replayItem(n), names = n.forecast.warned_tiers;
    assert.equal(it.warned_tier, names.length ? Lib.TIER_OF_NAME[names[names.length - 1]] : "safe", `${n.station} ${n.target_date}`);
    assert.equal(it.audio, undefined);
    assert.equal(it.advisory, undefined);
  }
  assert.equal(Lib.replayItem({ forecast: { median_c: 9, interval_80_c: [7, 11], probabilities: { watch: 0.1, frost_possible: 0, frost_likely: 0 }, warned_tiers: [] } }).warned_tier, "safe");
});

test("the replay card strings exist in en, hi and gu and say it is not live", () => {
  for (const lang of ["en", "hi", "gu"]) {
    for (const k of ["rn_btn", "rn_back", "rn_eyebrow", "rn_banner", "rn_observed_label", "rn_missing"]) assert.ok(S[lang][k], `${lang}.${k}`);
    for (const ph of ["{date}", "{place}"]) assert.ok(S[lang].rn_banner.includes(ph), `${lang} banner ${ph}`);
  }
  assert.match(S.en.rn_banner, /Not a live forecast\./);
});

test("a displayed percentage never contradicts the 30% warning trigger", () => {
  assert.equal(Lib.pct(0.296), 29); // would round to 30, but no warning was issued
  assert.equal(Lib.pct(0.2999), 29);
  assert.equal(Lib.pct(0.30), 30);
  assert.equal(Lib.pct(0.304), 30);
  assert.equal(Lib.pct(0.2951), 29);
  assert.equal(Lib.pct(0.3049), 30);
  assert.equal(Lib.pct(0.7066), 71); // otherwise normal rounding
  assert.equal(Lib.pct(0), 0);
  assert.equal(Lib.pct(1), 100);
  assert.equal(Lib.pct(0.294), 29);
});

test("for the ten replay nights no percentage contradicts the warned flag", () => {
  const seed = JSON.parse(readFileSync(new URL("../../web/assets/seed.json", import.meta.url), "utf8"));
  const names = { watch: "Watch", frost_possible: "Frost possible", frost_likely: "Frost likely" };
  for (const n of seed.replay.nights) {
    for (const [tier, p] of Object.entries(n.forecast.probabilities)) {
      const warned = n.forecast.warned_tiers.includes(names[tier]), shown = Lib.pct(p);
      assert.equal(shown >= 30, warned, `${n.station} ${n.target_date} ${tier}: ${p} shows ${shown}%, warned=${warned}`);
    }
  }
  const n21 = Lib.findNight(seed.replay.nights, "churu", "2024-12-21");
  assert.equal(Lib.pct(n21.forecast.probabilities.frost_likely), 29);
});

test("replay card rows: chips agree with the warned flag and the observed value for every level", () => {
  const seed = JSON.parse(readFileSync(new URL("../../web/assets/seed.json", import.meta.url), "utf8"));
  const names = { watch: "Watch", frost_possible: "Frost possible", frost_likely: "Frost likely" };
  assert.equal(seed.replay.nights.length, 10);
  for (const n of seed.replay.nights) {
    const facts = Lib.levelFacts(n);
    assert.deepEqual(facts.map((x) => [x.tier, x.threshold]), [["watch", 6], ["frost_possible", 4], ["frost_likely", 2]]);
    for (const x of facts) {
      const where = `${n.station} ${n.target_date} ${x.tier}`;
      assert.equal(x.warned, n.forecast.warned_tiers.includes(names[x.tier]), `${where} warned flag`);
      assert.equal(x.warned, x.pct >= 30, `${where} percentage vs warned`);
      assert.equal(x.happened, n.observed_min_c <= x.threshold, `${where} happened vs observed`);
      assert.equal(x.observed, n.observed_min_c);
      // the verdict word is exactly what warned and happened imply
      const word = x.warned ? (x.happened ? "hit" : "false_alarm") : (x.happened ? "miss" : "correct_none");
      assert.equal(x.word, word, `${where} verdict`);
    }
  }
  const n14 = Lib.findNight(seed.replay.nights, "churu", "2023-01-14");
  const f14 = Lib.levelFacts(n14);
  assert.deepEqual(f14.map((x) => x.word), ["hit", "miss", "miss"]);
  assert.equal(f14[1].pct, 11); // frost possible: not warned, 11%
});

test("the replay row strings exist in en, hi and gu with their placeholders", () => {
  const need = { rn_warned_yes: ["{pct}"], rn_warned_no: ["{pct}"], rn_happened_yes: ["{observed}"], rn_happened_no: ["{observed}"] };
  for (const lang of ["en", "hi", "gu"]) {
    for (const [k, phs] of Object.entries(need)) {
      assert.ok(S[lang][k], `${lang}.${k}`);
      for (const ph of phs) assert.ok(S[lang][k].includes(ph), `${lang}.${k} ${ph}`);
    }
  }
});
