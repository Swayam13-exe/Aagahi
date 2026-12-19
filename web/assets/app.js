/* Aagahi web app. Plain JS, no build step. Data comes from the API on the same origin. */
(function () {
  "use strict";
  var L = window.Lib, S = window.STRINGS;
  var params = new URLSearchParams(location.search);
  var API = (params.get("api") || "").replace(/\/$/, ""); // development override only; same origin otherwise
  var TIMEOUT_MS = 10000;
  var ROUTES = ["tonight", "replay", "accuracy", "about"];
  var state = { lang: "en", station: "churu", route: "tonight", seed: false, token: 0, audio: null };

  function store(key, value) {
    try {
      if (value === undefined) return window.localStorage.getItem(key);
      window.localStorage.setItem(key, value);
    } catch (e) { /* private mode or blocked storage: carry on without remembering */ }
    return null;
  }
  function pick(value, allowed, fallback) { return allowed.indexOf(value) >= 0 ? value : fallback; }
  state.lang = pick(params.get("lang") || store("lang"), ["en", "hi", "gu"], "en");
  if (params.get("shot")) document.documentElement.className = "shot"; // development: static nav for full-page captures
  state.station = pick(params.get("station") || store("station"), L.STATIONS, "churu");

  function t(key) {
    var v = S[state.lang] && S[state.lang][key];
    if (v === undefined) v = S.en[key];
    return v === undefined ? key : v;
  }
  function f(key, values) { return L.fill(t(key), values); }
  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function $(id) { return document.getElementById(id); }

  // ---------- data ----------
  function getJSON(path) {
    var ctl = typeof AbortController === "function" ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, TIMEOUT_MS);
    return fetch(API + path, ctl ? { signal: ctl.signal } : {}).then(function (r) {
      clearTimeout(timer);
      return r.json().catch(function () { return {}; }).then(function (data) { return { status: r.status, data: data }; });
    }, function (e) { clearTimeout(timer); throw e; });
  }
  var seedPromise = null;
  function loadSeed() {
    if (!seedPromise) {
      seedPromise = fetch("/assets/seed.json").then(function (r) {
        if (!r.ok) throw new Error("no seed");
        return r.json();
      });
    }
    return seedPromise;
  }

  // Returns {status, item, seed}. A network failure or 5xx falls back to the bundled snapshot.
  function loadForecast(station) {
    return getJSON("/forecast/" + station).then(function (res) {
      if (res.status >= 500) throw new Error("server " + res.status);
      return { status: res.status, item: res.data, seed: false };
    }).catch(function () {
      return loadSeed().then(function (seed) {
        return { status: 200, item: seed.forecasts[station], seed: seed };
      });
    });
  }

  // ---------- shared chrome ----------
  function setChrome() {
    document.documentElement.lang = state.lang;
    $("brand").setAttribute("aria-label", t("brand_home"));
    $("brand-tag").textContent = t("tagline");
    $("skip").textContent = t("skip");
    $("langs").setAttribute("aria-label", t("lang_label"));
    Array.prototype.forEach.call(document.querySelectorAll("#langs button"), function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-lang") === state.lang));
    });
    Array.prototype.forEach.call(document.querySelectorAll("#tabs a, #topnav a"), function (a) {
      var r = a.getAttribute("data-route");
      a.querySelector("span").textContent = t("nav_" + r);
      if (r === state.route) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    $("trust-cap").textContent = t("nav_trust_group");
    $("tabs-cap").textContent = t("nav_trust_short");
    $("credits").textContent = t("credits");
    $("not-official").textContent = t("not_official");
    if (state.route !== "tonight") document.body.setAttribute("data-tier", "none");
  }

  function setBanner(html) { $("banner").innerHTML = html || ""; }
  function seedBanner(seed) {
    setBanner(seed ? '<div class="banner" role="status"><strong>' + esc(f("seed_banner", { when: L.fmtIssued(seed.generated_at, t("months")) })) + "</strong></div>" : "");
  }

  // ---------- Tonight ----------
  function tierName(tier, withEnglish) {
    var name = esc(t("tier_" + tier));
    if (withEnglish && state.lang !== "en") name += '<span class="en" lang="en">' + esc(S.en["tier_" + tier]) + "</span>";
    return name;
  }
  function style(tier) { return "--tc:" + L.TIER_STYLE[tier].color; }
  function glyph(tier) { return '<span class="g" aria-hidden="true">' + L.TIER_STYLE[tier].glyph + "</span>"; }
  var PLAY = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 2.5v11l9-5.5z"/></svg>';

  // Forecasts are kept for the visit, so switching places is instant; Retry clears them.
  state.cache = {};
  var locationsPromise = null;
  function getForecast(station) {
    if (state.cache[station]) return Promise.resolve(state.cache[station]);
    return loadForecast(station).then(function (res) { state.cache[station] = res; return res; });
  }
  function loadLocations() {
    if (!locationsPromise) {
      locationsPromise = getJSON("/locations").then(function (res) {
        if (res.status >= 500 || !res.data.stations) throw new Error("locations");
        return res.data;
      }).catch(function () { return loadSeed().then(function (seed) { return seed.locations; }); });
      locationsPromise.catch(function () { locationsPromise = null; });
    }
    return locationsPromise;
  }
  function wantsMap() { return !!(window.matchMedia && window.matchMedia("(min-width: 1000px)").matches); }

  function pickerHtml() {
    return '<div class="stations" role="radiogroup" aria-label="' + esc(t("station_label")) + '">' +
      L.STATIONS.map(function (id) {
        var on = id === state.station;
        return '<button type="button" role="radio" aria-checked="' + on + '" data-station="' + id + '">' + esc(t("st_" + id)) + "</button>";
      }).join("") + "</div>";
  }

  // ---- schematic map: positions from latitude and longitude only ----
  function shapeSvg(kind, tier) {
    if (kind === "tier") {
      var c = L.TIER_STYLE[tier].color, sh = L.TIER_STYLE[tier].shape;
      if (sh === "circle") return '<circle class="shape" r="7.5" fill="' + c + '"/>';
      if (sh === "triangle") return '<path class="shape" d="M0 -9L8.5 6H-8.5z" fill="' + c + '"/>';
      if (sh === "diamond") return '<path class="shape" d="M0 -9.5L9 0L0 9.5L-9 0z" fill="' + c + '"/>';
      return '<rect class="shape" x="-7" y="-7" width="14" height="14" fill="' + c + '"/>';
    }
    if (kind === "loading") return '<circle r="4" fill="#B7BFCE"/>';
    if (kind === "past") return '<circle class="past" r="7.5"/>';
    return '<circle class="grey" r="8.5"/><path d="M-4 0h8" stroke="#2A3145" stroke-width="2"/>';
  }
  function markerWord(m) {
    return m.kind === "tier" ? t("tier_" + m.tier) : m.kind === "past" ? t("map_waiting") : m.kind === "stale" ? t("map_out") : m.kind === "missing" ? t("map_none") : t("map_loading");
  }
  // Label side per place, chosen so names never overlap (Bikaner sits just west of Churu).
  var LABEL_LEFT = ["bikaner"];
  function mapSvg(locations, size) {
    var byId = {};
    locations.stations.forEach(function (s) { byId[s.id] = s; });
    var list = L.STATIONS.filter(function (id) { return byId[id]; }).map(function (id) { return byId[id]; });
    // The plot fills the space the card gives the map; the schematic is re-projected to that aspect ratio.
    var box = size || { w: 520, h: 420 }, W = Math.max(200, box.w - 40 - 90), H = Math.max(200, box.h - 24 - 30);
    var lay = L.mapLayout(list, W, 0.45, H / W);
    var s = '<svg class="map" viewBox="-40 -24 ' + box.w + " " + box.h + '" aria-hidden="false" role="radiogroup" aria-label="' + esc(t("map_title")) + '">';
    lay.grid.lats.forEach(function (a) {
      var y = lay.y(a);
      s += '<line class="grat" x1="0" x2="' + W + '" y1="' + y + '" y2="' + y + '"/><text class="gl" x="-6" y="' + (y + 4) + '" text-anchor="end">' + a + "\u00B0N</text>";
    });
    lay.grid.lons.forEach(function (o) {
      var x = lay.x(o);
      s += '<line class="grat" y1="0" y2="' + H + '" x1="' + x + '" x2="' + x + '"/><text class="gl" y="' + (H + 16) + '" x="' + x + '" text-anchor="middle">' + o + "\u00B0E</text>";
    });
    var km = 100 * lay.pxPerKm;
    s += '<g transform="translate(' + (W - km - 4) + " " + (H - 14) + ')"><line class="scale" x1="0" x2="' + km.toFixed(1) + '" y1="0" y2="0"/><line class="scale" x1="0" x2="0" y1="-4" y2="4"/><line class="scale" x1="' + km.toFixed(1) +
      '" x2="' + km.toFixed(1) + '" y1="-4" y2="4"/><text class="gl" x="' + (km / 2).toFixed(1) + '" y="-7" text-anchor="middle">100 km</text></g>';
    s += '<g transform="translate(16 -6)"><path d="M0 -2L6 12L0 9L-6 12z" fill="#E2E7F5"/><text class="gl" y="26" text-anchor="middle">N</text></g>';
    list.forEach(function (st) {
      var p = lay.points[st.id], m = L.mapMarker(state.cache[st.id]), on = st.id === state.station;
      var left = LABEL_LEFT.indexOf(st.id) >= 0, tx = left ? -24 : 24, anchor = left ? "end" : "start";
      s += '<g class="stn" transform="translate(' + p.x + " " + p.y + ')" role="radio" tabindex="0" aria-checked="' + on + '" data-station="' + st.id + '" aria-label="' +
        esc(t("st_" + st.id) + ": " + markerWord(m)) + '"><circle r="26" fill="transparent"/><circle class="foc" r="25"/><circle class="sel" r="21"/><circle class="disc" r="16"/>' + shapeSvg(m.kind, m.tier) +
        '<text class="nm" x="' + tx + '" y="' + (m.kind === "past" ? 6 : -2) + '" text-anchor="' + anchor + '">' + esc(t("st_" + st.id)) + '</text><text class="st" x="' + tx + '" y="17" text-anchor="' + anchor + '">' + (m.kind === "past" ? "" : esc(markerWord(m))) + "</text></g>";
    });
    return s + "</svg>";
  }
  function mapKey() {
    return '<ul class="mapkey" aria-label="' + esc(t("map_key")) + '">' + L.TIERS.map(function (x) {
      return '<li style="' + style(x) + '">' + glyph(x) + esc(t("tier_" + x)) + "</li>";
    }).join("") + '<li><span aria-hidden="true" style="color:#59627A;margin-right:4px">\u25CC</span>' + esc(t("map_out")) + '</li><li><span aria-hidden="true" style="color:#5A7599;margin-right:4px">\u25CB</span>' + esc(t("map_waiting")) + "</li></ul>";
  }
  function mapCardHtml() {
    return '<section class="mapcard" aria-labelledby="map-h"><h2 id="map-h">' + esc(t("map_title")) + '</h2><p class="hint">' + esc(t("map_hint")) + "</p>" +
      '<div id="map-slot"><div class="skeleton" style="height:100%;margin-top:12px"></div></div>' + mapKey() + '<p class="note-map" style="margin-top:6px">' + esc(t("map_note")) + "</p></section>";
  }
  var mapObs = null, mapObserved = null, mapSized = "";
  function watchMap(slot) {
    if (!window.ResizeObserver || mapObserved === slot) return;
    if (mapObs) mapObs.disconnect();
    mapObserved = slot;
    mapObs = new window.ResizeObserver(function () {
      var key = slot.clientWidth + "x" + slot.clientHeight;
      if (key !== mapSized && slot.isConnected) drawMap();
    });
    mapObs.observe(slot);
  }
  function drawMap() {
    var slot = $("map-slot");
    if (!slot || !state.locations) return;
    watchMap(slot);
    mapSized = slot.clientWidth + "x" + slot.clientHeight;
    var focused = document.activeElement && document.activeElement.closest && document.activeElement.closest("#map-slot [data-station]");
    var w = slot.clientWidth, h = slot.clientHeight;
    if (!w || !h) return;
    slot.innerHTML = mapSvg(state.locations, { w: w, h: h });
    if (focused) { var again = slot.querySelector('[data-station="' + focused.getAttribute("data-station") + '"]'); if (again) again.focus(); }
  }

  function horizonSvg() {
    // Far ridge, a mid field and a near field with faint furrows, all darker than the sky above.
    var furrows = "";
    for (var i = -8; i <= 8; i++) furrows += '<path d="M' + (720 + i * 40) + " 112 L" + (720 + i * 190) + ' 132"/>';
    return '<svg class="horizon" viewBox="0 0 1440 132" preserveAspectRatio="none" aria-hidden="true">' +
      '<path d="M0 70 C120 58 220 52 340 60 C470 69 560 48 700 52 C840 56 930 74 1060 66 C1190 58 1300 46 1440 56 V132 H0Z" fill="rgba(10,12,36,.38)"/>' +
      '<path d="M0 92 C160 82 300 88 460 84 C640 79 760 92 940 90 C1120 88 1280 80 1440 86 V132 H0Z" fill="rgba(8,10,30,.62)"/>' +
      '<path d="M0 112 C240 106 480 110 720 108 C960 106 1200 110 1440 106 V132 H0Z" fill="rgba(6,8,24,.88)"/>' +
      '<g stroke="rgba(255,255,255,.05)" stroke-width="1.2">' + furrows + "</g></svg>";
  }

  // ---- forecast blocks ----
  function bandSvg(item) {
    var W = 340, X0 = 12, X1 = 328, y = function (t0) { return X0 + (X1 - X0) * L.scalePct(t0) / 100; };
    var lo = item.interval_80_c[0], hi = item.interval_80_c[1], med = item.median_c;
    var s = '<svg class="band" viewBox="0 0 ' + W + ' 150" role="img" aria-label="' +
      esc(t("band_title") + ": " + L.fmtTemp(lo) + " \u2013 " + L.fmtTemp(hi) + " \u00B0C, " + t("band_median") + " " + L.fmtTemp(med) + " \u00B0C") + '">';
    L.TRIGGER_TIERS.forEach(function (tt) {
      var x = y(tt[1]), c = L.TIER_STYLE[tt[0]];
      s += '<line x1="' + x + '" x2="' + x + '" y1="36" y2="112" stroke="' + c.color + '" stroke-width="4" stroke-dasharray="7 4"/>' +
           '<text x="' + x + '" y="32" text-anchor="middle" fill="' + c.color + '" stroke="#16224A" stroke-width=".8" style="paint-order:stroke;font-size:18px">' + c.glyph + "</text>" +
           '<text x="' + x + '" y="12" text-anchor="middle" style="font-size:12px;font-weight:700">' + tt[1] + "\u00B0</text>";
    });
    s += '<rect class="rng" x="' + y(lo) + '" y="52" width="' + Math.max(3, y(hi) - y(lo)) + '" height="44" rx="4"/>' +
         '<line class="rng-edge" x1="' + y(lo) + '" x2="' + y(lo) + '" y1="48" y2="100"/>' +
         '<line class="rng-edge" x1="' + y(hi) + '" x2="' + y(hi) + '" y1="48" y2="100"/>' +
         '<circle class="med" cx="' + y(med) + '" cy="74" r="12"/>';
    s += '<line class="ax" x1="' + X0 + '" x2="' + X1 + '" y1="116" y2="116"/>';
    for (var v = L.SCALE.min; v <= L.SCALE.max; v += 2) {
      var major = v % 4 === 0;
      s += '<line class="ax" x1="' + y(v) + '" x2="' + y(v) + '" y1="116" y2="' + (major ? 124 : 120) + '"/>';
      if (major) s += '<text x="' + y(v) + '" y="140" text-anchor="middle">' + L.fmtTemp(v).replace(".0", "") + "</text>";
    }
    return s + "</svg>";
  }

  function chancesHtml(item) {
    return '<ul class="chances">' + L.TRIGGER_TIERS.map(function (tt) {
      var p = item.probabilities[tt[0]];
      return '<li style="' + style(tt[0]) + '"><div class="row"><span>' + glyph(tt[0]) +
        esc(f("chance_row", { temp: tt[1] + " \u00B0C" })) + " \u00B7 " + esc(t("tier_" + tt[0])) + "</span><span>" + L.pct(p) + "%</span></div>" +
        '<div class="track" role="img" aria-label="' + esc(t("tier_" + tt[0]) + " " + L.pct(p) + "%") + '"><div class="fill" style="width:' + L.pct(p) +
        '%"></div><div class="trigger" style="left:30%"></div></div></li>';
    }).join("") + '</ul><p class="small" style="margin-top:12px">' + esc(f("trigger_note", { trigger: 30 })) + "</p>";
  }

  function tierBlock(item) {
    var tier = item.warned_tier;
    var why = tier === "safe" ? f("no_warning", { trigger: 30 })
      : f("warned_for", { pct: L.pct(item.probabilities[tier]), temp: L.TRIGGER_TIERS.filter(function (x) { return x[0] === tier; })[0][1] });
    return '<div class="tier" style="' + style(tier) + '"><span class="glyph" aria-hidden="true">' + L.TIER_STYLE[tier].glyph +
      '</span><h2 class="name" id="tier-h"><span class="sr">' + esc(t("warning_for")) + ": </span>" + tierName(tier, true) + '</h2><p class="why">' + esc(why) + "</p></div>";
  }
  function tempBlock(item) {
    return '<p class="kicker">' + esc(t("median_label")) + '</p><p class="temp-big">' + esc(L.fmtTemp(item.median_c)) + '<span class="u">\u00B0C</span></p>' +
      '<p class="range">' + esc(f("range_label", { low: L.fmtTemp(item.interval_80_c[0]) + " \u00B0C", high: L.fmtTemp(item.interval_80_c[1]) + " \u00B0C" })) + "</p>";
  }
  // The one compact line under the warning block. The counts appear here and nowhere else.
  function evidenceLine(item) {
    var et = L.evidenceTier(item), ev = item.evidence[et];
    var named = item.warned_tier === "safe" ? t("tier_" + et) : null;
    return '<p class="evline" style="' + style(et) + '">' + glyph(et) + esc(L.evidenceSentence(ev, t("st_" + item.location), t, named)) + "</p>";
  }
  function audioHtml(item) {
    var ok = item.audio_status === "ok" && item.audio_urls && (item.audio_urls.hi || item.audio_urls.en);
    var h = '<div class="audio" role="group" aria-label="' + esc(t("audio_title")) + '"><span class="lbl">' + esc(t("audio_title")) + "</span>";
    if (ok) {
      h += ["hi", "en"].filter(function (l) { return item.audio_urls[l]; }).map(function (l) {
        return '<button type="button" class="btn alt" aria-pressed="false" data-audio="' + l + '" data-url="' + esc(item.audio_urls[l]) + '">' + PLAY +
          esc(f("audio_play", { language: t("audio_" + l) })) + "</button>";
      }).join("") + '<span class="small" id="audio-status" role="status"></span>';
    } else {
      h += '<span class="small">' + esc(t("audio_missing")) + "</span>";
    }
    h += "</div>";
    if (state.lang === "gu") h += '<p class="small" style="margin-top:6px">' + esc(t("audio_gu_note")) + "</p>";
    return h;
  }

  function summaryHtml(item, seed, replay) {
    return '<section class="card summary fade" aria-labelledby="tier-h">' +
      (seed ? '<p style="margin-bottom:12px"><span class="label untested">' + esc(t("sample_label")) + "</span></p>" : "") +
      tierBlock(item) +
      '<div class="sum-grid"><div>' + tempBlock(item) + '</div><div><p class="kicker">' + esc(t("action_title")) + '</p><p class="action" lang="' + state.lang + '">' +
      esc(t("action_" + item.warned_tier)) + "</p></div></div>" +
      '<div class="sum-chances"><p class="kicker">' + esc(t("chances_title")) + "</p>" + chancesHtml(item) + "</div>" +
      (replay ? "" : audioHtml(item)) +
      '<div class="sum-foot">' + (replay ? "" : evidenceLine(item)) + '<p class="airline">' + esc(t("air_line")) + "</p></div></section>";
  }

  // Lower on the page: what the labels mean and the other levels at this place (no counts repeated).
  function evidenceHtml(item) {
    var et = L.evidenceTier(item), ev = item.evidence[et];
    var others = L.TIERS.slice(1).filter(function (x) { return x !== et; }).map(function (x) {
      var e = item.evidence[x];
      return '<li style="' + style(x) + '">' + glyph(x) + esc(t("tier_" + x)) + ": <strong>" + esc(t("label_" + e.label)) + "</strong></li>";
    }).join("");
    return '<section class="card" aria-labelledby="ev-h"><h2 id="ev-h">' + esc(t("evidence_title")) + "</h2>" +
      "<p>" + esc(t("meaning_" + ev.label)) + "</p>" +
      '<h3 style="margin-top:16px">' + esc(t("evidence_other")) + '</h3><ul class="chances" style="margin:0">' + others + "</ul></section>";
  }

  function detailsHtml(item) {
    var crops = (item.crops || []).map(function (c) { return '<span class="chip">' + esc(t("crop_" + c)) + "</span>"; }).join("");
    var warm = L.WARM_NOTE_STATIONS.indexOf(item.location) >= 0
      ? '<div class="note warn" role="note"><strong>' + esc(t("warm_note_title")) + "</strong> " + esc(t("warm_note")) + "</div>" : "";
    // Two stacks of cards, each card as tall as its own content (no stretched, empty bottoms).
    return '<div class="wrap body fade"><div class="stack">' + warm + '<div class="dgrid"><div class="dcol">' +
      '<section class="card" aria-labelledby="bd-h"><h2 id="bd-h">' + esc(t("band_title")) + "</h2>" + bandSvg(item) +
      '<p class="issued">' + esc(f("issued", { issued: L.fmtIssued(item.issued_at, t("months")) })) + "</p></section>" +
      '<section class="card" aria-labelledby="ad-h"><h2 id="ad-h">' + esc(t("advice_title")) + "</h2>" +
      '<h3>' + esc(t("crops_title")) + "</h3><div>" + crops + "</div>" +
      '<p class="small" style="margin-top:6px">' + esc(t("crops_note")) + "</p>" +
      '<details style="margin-top:8px"><summary>' + esc(t("full_advisory")) + '</summary><p class="advisory" lang="' + state.lang + '">' +
      esc(item.advisory[state.lang] || item.advisory.en) + "</p></details></section></div>" +
      '<div class="dcol">' + evidenceHtml(item) +
      '<section class="card" aria-labelledby="cv-h"><h2 id="cv-h">' + esc(t("caveat_title")) + "</h2>" +
      "<p>" + esc(t("caveat")) + '</p><p style="margin-top:12px"><strong>' + esc(t("safe_note")) + "</strong></p></section>" +
      "</div></div>" + footNotes() + "</div></div>";
  }
  // Only the translation draft note; the model version is in small print on About.
  function footNotes() {
    return state.lang !== "en" ? '<div class="foot-notes"><p class="small">' + esc(t("draft_note")) + "</p></div>" : "";
  }

  // The out-of-date forecast, shown only inside a collapsed block and labelled.
  function ghostHtml(item) {
    return tierBlock(item) + '<div style="margin-top:16px">' + tempBlock(item) + "</div>" + chancesHtml(item) +
      '<p class="issued">' + esc(f("issued", { issued: L.fmtIssued(item.issued_at, t("months")) })) + "</p>";
  }
  // A stale or missing forecast: say so, show no tier or number as current.
  function problemHtml(kind, item, station) {
    var months = t("months"), name = t("st_" + station);
    if (kind === "missing") {
      return '<div class="alert fade" role="alert"><h2>' + esc(t("missing_title")) + "</h2><p>" + esc(f("missing_body", { station: name })) + "</p></div>";
    }
    if (kind === "past") {
      return '<div class="stack fade"><div class="info" role="status"><p>' + esc(f("past_banner", { date: L.fmtDate(item.forecast_date, months) })) + "</p></div>" +
        '<section class="card pastcard" aria-labelledby="past-h"><h2 id="past-h">' + esc(f("past_head", { date: L.fmtDate(item.forecast_date, months) })) +
        '</h2><p><span class="label untested">' + esc(t("past_label")) + '</span></p><div class="ghost">' + ghostHtml(item) + "</div></section></div>";
    }
    return '<div class="stack fade"><div class="alert" role="alert"><h2>' + esc(t("stale_title")) + "</h2><p>" +
      esc(f("stale_body", { station: name, issued: L.fmtIssued(item.issued_at, months), date: L.fmtDate(item.forecast_date, months) })) + "</p>" +
      (item.freshness_note ? '<p class="small" style="margin-top:6px">' + esc(item.freshness_note) + "</p>" : "") + "</div>" +
      '<details class="card"><summary>' + esc(t("stale_show")) + '</summary><p><span class="label untested">' + esc(t("stale_label")) +
      '</span></p><div class="ghost">' + ghostHtml(item) + "</div></details></div>";
  }
  function errorHtml() {
    return '<div class="alert" role="alert"><h2>' + esc(t("error_title")) + "</h2><p>" + esc(t("error_body")) +
      '</p><div class="row-btns"><button type="button" class="btn" id="retry">' + esc(t("retry")) + "</button></div></div>";
  }

  function heroHtml(station, meta, right) {
    return '<section class="hero">' + horizonSvg() + '<div class="wrap"><p class="eyebrow">' + esc(t("tonight_eyebrow")) + '</p><h1 class="place">' + esc(t("st_" + station)) + "</h1>" +
      (meta ? '<p class="meta">' + meta + "</p>" : "") + pickerHtml() +
      '<div class="hero-grid">' + mapCardHtml() + '<div class="hero-right">' + right + "</div></div></div></section>";
  }
  function metaLine(item) {
    var months = t("months"), crops = (item.crops || []).map(function (c) { return t("crop_" + c); }).join(", ");
    return esc(f("morning_of", { date: L.fmtDate(item.forecast_date, months) })) + " \u00B7 " + esc(f("issued", { issued: L.fmtIssued(item.issued_at, months) })) +
      (crops ? " \u00B7 " + esc(crops) : "");
  }

  function renderTonight() {
    var token = ++state.token, main = $("main"), station = state.station;
    var cached = state.cache[station];
    if (!cached) {
      main.innerHTML = heroHtml(station, "", '<div class="skeleton" role="status" aria-label="' + esc(t("loading")) + '" style="height:26rem"></div>');
      drawMap();
    }
    getForecast(station).then(function (res) {
      if (token !== state.token) return;
      var kind = L.viewState(res.item, res.status), item = res.item;
      document.body.setAttribute("data-tier", kind === "current" ? item.warned_tier : kind === "past" ? "past" : "stale");
      seedBanner(res.seed);
      if (kind === "current") main.innerHTML = heroHtml(station, metaLine(item), summaryHtml(item, res.seed)) + detailsHtml(item);
      else main.innerHTML = heroHtml(station, "", problemHtml(kind, item, station)) + '<div class="wrap body">' + footNotes() + "</div>";
      drawMap();
      refocus();
    }).catch(function () {
      if (token !== state.token) return;
      document.body.setAttribute("data-tier", "stale");
      setBanner("");
      main.innerHTML = heroHtml(station, "", errorHtml());
      drawMap();
    });
    if (wantsMap()) {
      loadLocations().then(function (locs) {
        state.locations = locs;
        if (token === state.token) drawMap();
        L.STATIONS.forEach(function (id) {
          getForecast(id).then(function () { if (token === state.token) drawMap(); }, function () {});
        });
      }, function () {});
    }
  }
  // After a re-render, put keyboard focus back on the place that was just chosen.
  function refocus() {
    if (!state.refocus) return;
    var el = document.querySelector(state.refocus + '[data-station="' + state.station + '"]');
    state.refocus = null;
    if (el) el.focus();
  }

  // ---------- Replay ----------
  var chartLib = null, chart = null;
  function loadChartLib() {
    if (window.Chart) return Promise.resolve();
    if (!chartLib) chartLib = new Promise(function (ok, fail) {
      var el = document.createElement("script");
      el.src = "/assets/chart.umd.min.js"; el.onload = ok; el.onerror = fail;
      document.head.appendChild(el);
    });
    return chartLib;
  }

  function loadReplay() {
    return getJSON("/replay").then(function (res) {
      if (res.status >= 500 || !res.data.nights) throw new Error("replay " + res.status);
      return { data: res.data, seed: false };
    }).catch(function () {
      return loadSeed().then(function (seed) { return { data: seed.replay, seed: seed }; });
    });
  }

  var ICON = { hit: "\u2713", miss: "\u2717", false_alarm: "!", correct_none: "\u2013" };
  function longDate(iso) { return L.fmtDate(iso, t("months")) + " " + iso.slice(0, 4); }

  function captionHtml(data, nights) {
    var parts = [], n17 = L.findNight(nights, "churu", "2023-01-17"), n14 = L.findNight(nights, "churu", "2023-01-14");
    var allHit = function (n) { return Object.keys(n.outcome).every(function (k) { return n.outcome[k] === "hit"; }); };
    if (n17 && allHit(n17)) parts.push(f("cap_caught", { date: longDate(n17.target_date), median: L.fmtTemp(n17.forecast.median_c), observed: L.fmtTemp(n17.observed_min_c) }));
    if (n14 && n14.outcome["Watch"] === "hit" && n14.outcome["Frost possible"] === "miss" && n14.outcome["Frost likely"] === "miss") {
      parts.push(f("cap_missed", { date: longDate(n14.target_date), median: L.fmtTemp(n14.forecast.median_c), raw: L.fmtTemp(n14.inputs.jma_raw_min_c),
        observed: L.fmtTemp(n14.observed_min_c), pct: L.pct(n14.forecast.probabilities.watch) }));
    }
    var c = data.outcome_counts && data.outcome_counts["Frost possible"];
    if (c) parts.push(f("cap_counts", { n: nights.length, hit: c.hit || 0, miss: c.miss || 0, fa: c["false alarm"] || 0, ok: c["correct no-warning"] || 0 }));
    var fa = nights.filter(function (n) { return n.outcome["Frost possible"] === "false alarm"; }).length;
    if (fa) parts.push(f("cap_false", { fa: fa }));
    parts.push(t("cap_limit"));
    return '<section class="card" aria-labelledby="wh-h"><h2 id="wh-h">' + esc(t("what_happened_title")) + "</h2>" +
      parts.map(function (x) { return "<p style=\"margin-top:.5rem\">" + esc(x) + "</p>"; }).join("") + "</section>";
  }

  function outcomeRows(n) {
    return Object.keys(L.TIER_OF_NAME).map(function (name) {
      var tier = L.TIER_OF_NAME[name], word = L.outcomeWord(n.outcome[name]);
      return '<li style="' + style(tier) + '" class="out ' + word + '"><span class="ico" aria-hidden="true">' + ICON[word] + '</span><span class="out-body">' +
        glyph(tier) + "<strong>" + esc(t("tier_" + tier)) + ":</strong> " + esc(t("out_" + word)) +
        ' <span class="small">(' + esc(t("out_" + word + "_long")) + ")</span></span></li>";
    }).join("");
  }
  // The replay card's hit/miss rows: verdict, two fact chips (warned / happened), one plain line. Replay data only.
  function levelRows(n) {
    return L.levelFacts(n).map(function (x) {
      var w = esc(f(x.warned ? "rn_warned_yes" : "rn_warned_no", { pct: x.pct })),
          h = esc(f(x.happened ? "rn_happened_yes" : "rn_happened_no", { observed: L.fmtTemp(x.observed) }));
      return '<li style="' + style(x.tier) + '" class="out ' + x.word + '"><p class="lv-head"><span class="ico" aria-hidden="true">' + ICON[x.word] + "</span>" +
        glyph(x.tier) + "<strong>" + esc(t("tier_" + x.tier)) + ":</strong> " + esc(t("out_" + x.word)) + '</p><p class="lv-chips"><span class="fact">' + w +
        '</span><span class="fact">' + h + '</span></p><p class="lv-line">' + esc(t("out_" + x.word + "_long")) + "</p></li>";
    }).join("");
  }
  function nightHref(n) { return "#/replay/night/" + n.station + "/" + n.target_date; }
  function nightCard(n) {
    var rows = outcomeRows(n);
    var fold = n.evaluation === "lowo" ? S.en.ev_held : S.en.ev_final;
    return '<article class="card night"><h3>' + esc(t("st_" + n.station)) + " \u00B7 " + esc(longDate(n.target_date)) + "</h3>" +
      '<p class="small" lang="en">' + esc(n.why) + (n.why.indexOf("(" + fold + ")") >= 0 ? "" : " (" + esc(fold) + ")") + "</p>" +
      "<p>" + esc(f("night_forecast", { median: L.fmtTemp(n.forecast.median_c), low: L.fmtTemp(n.forecast.interval_80_c[0]), high: L.fmtTemp(n.forecast.interval_80_c[1]) })) + "</p>" +
      "<p><strong>" + esc(f("night_observed", { observed: L.fmtTemp(n.observed_min_c) })) + "</strong></p>" +
      '<ul class="outs">' + rows + '</ul><p class="night-act"><a class="btn alt" href="' + esc(nightHref(n)) + '">' + esc(t("rn_btn")) + "</a></p></article>";
  }

  function legendHtml() {
    return '<ul class="legend small"><li><span class="sw sw-band"></span>' + esc(t("lg_band")) + '</li><li><span class="sw sw-med"></span>' + esc(t("lg_median")) +
      '</li><li><span class="sw sw-obs"></span>' + esc(t("lg_observed")) + "</li>" +
      "<li>" + esc(t("lg_lines")) + " " + L.TRIGGER_TIERS.map(function (x) { return '<span style="' + style(x[0]) + '">' + glyph(x[0]) + esc(t("tier_" + x[0]) + " " + x[1] + "\u00B0") + "</span>"; }).join(" ") + "</li></ul>";
  }

  function drawChart(nights) {
    var canvas = $("replay-chart");
    if (!canvas || !window.Chart) { var w = $("chart-wrap"); if (w) w.innerHTML = '<p class="small">' + esc(t("chart_unavailable")) + "</p>"; return; }
    if (chart) { chart.destroy(); chart = null; }
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches, wide = wantsMap();
    var labels = nights.map(function (n) { return [t("st_" + n.station), L.shortDate(n.target_date)]; });
    var lines = L.TRIGGER_TIERS.map(function (x) {
      return { type: "line", label: t("tier_" + x[0]), data: nights.map(function () { return x[1]; }), borderColor: L.TIER_STYLE[x[0]].color,
               borderDash: [6, 4], borderWidth: 3, pointRadius: 0, order: 5 };
    });
    chart = new window.Chart(canvas.getContext("2d"), {
      data: { labels: labels, datasets: [
        { type: "bar", label: t("lg_band"), data: nights.map(function (n) { return n.forecast.interval_80_c; }), backgroundColor: "rgba(22,34,74,.18)",
          borderColor: "#16224A", borderWidth: 2, barPercentage: 0.45, order: 4 },
        { type: "line", label: t("lg_median"), data: nights.map(function (n) { return n.forecast.median_c; }), showLine: false, pointStyle: "circle",
          pointRadius: 7, backgroundColor: "#16224A", borderColor: "#FFFFFF", pointBorderWidth: 2, order: 2 },
        { type: "line", label: t("lg_observed"), data: nights.map(function (n) { return n.observed_min_c; }), showLine: false, pointStyle: "rectRot",
          pointRadius: 9, backgroundColor: "#E2693A", borderColor: "#1A2033", pointBorderWidth: 2, order: 1 }
      ].concat(lines) },
      options: { responsive: true, maintainAspectRatio: false, animation: reduce ? false : { duration: 300 },
        plugins: { legend: { display: false } },
        scales: { y: { title: { display: true, text: "\u00B0C" }, suggestedMin: -6, suggestedMax: 12, grid: { color: "#E1E6EF" } },
                  x: { ticks: { font: { size: wide ? 12 : 10 }, maxRotation: 0 }, grid: { display: false } } } }
    });
  }

  // The page band for the evidence screens and About: the same night sky as Tonight, shorter.
  function pageHead(titleKey, introKey, trust) {
    return '<section class="hero pagehead">' + horizonSvg() + '<div class="wrap">' +
      (trust ? '<p><span class="tag">' + esc(t("nav_trust_group")) + "</span></p>" : "") +
      "<h1>" + esc(t(titleKey)) + "</h1>" + (trust ? "<p>" + esc(t("trust_subtitle")) + "</p>" : "") +
      (introKey ? "<p>" + esc(t(introKey)) + "</p>" : "") + "</div></section>";
  }
  function retryHtml(titleKey) {
    return '<div class="alert" role="alert"><h2>' + esc(t(titleKey)) + "</h2><p>" + esc(t("error_body")) +
      '</p><div class="row-btns"><button type="button" class="btn" id="retry">' + esc(t("retry")) + "</button></div></div>";
  }

  function renderReplay() {
    var token = ++state.token, main = $("main"), head = pageHead("replay_title", "replay_intro", true);
    setBanner("");
    main.innerHTML = head + '<div class="wrap body"><div class="skeleton" role="status" aria-label="' + esc(t("replay_loading")) + '"></div></div>';
    loadReplay().then(function (res) {
      if (token !== state.token) return;
      var data = res.data, nights = L.sortNights(data.nights);
      seedBanner(res.seed);
      main.innerHTML = head + '<div class="wrap body fade"><div class="stack">' +
        '<div class="split"><section class="card" aria-labelledby="ch-h"><h2 id="ch-h">' + esc(t("chart_title")) + '</h2><p class="small mob-only">' + esc(t("chart_scroll")) + "</p>" +
        '<div class="chartscroll" id="chart-wrap" tabindex="0" role="group" aria-label="' + esc(t("chart_alt")) + '"><div class="chartbox"><canvas id="replay-chart" aria-label="' + esc(t("chart_alt")) + '" role="img"></canvas></div></div>' +
        legendHtml() + "</section>" + captionHtml(data, nights) + "</div>" +
        "<h2>" + esc(t("nights_title")) + '</h2><div class="grid3">' + nights.map(nightCard).join("") + "</div>" +
        '<details class="card rulecard"><summary>' + esc(t("rule_title")) + '</summary><pre class="rule" lang="en">' + esc(data.rule) + "</pre></details></div></div>";
      loadChartLib().then(function () { if (token === state.token) drawChart(nights); }, function () { if (token === state.token) drawChart(nights); });
    }).catch(function () {
      if (token !== state.token) return;
      main.innerHTML = head + '<div class="wrap body">' + retryHtml("replay_error_title") + "</div>";
    });
  }

  // One replay night as a forecast card, filled only from that night's replay row. Not Tonight: it carries its own banner.
  function renderNight(station, date) {
    var token = ++state.token, main = $("main");
    setBanner("");
    main.innerHTML = '<div class="wrap body"><div class="skeleton" role="status" aria-label="' + esc(t("replay_loading")) + '"></div></div>';
    loadReplay().then(function (res) {
      if (token !== state.token) return;
      var n = L.findNight(res.data.nights, station, date);
      seedBanner(res.seed);
      if (!n) {
        document.body.setAttribute("data-tier", "none");
        main.innerHTML = '<div class="wrap body"><p>' + esc(t("rn_missing")) + '</p><p><a class="btn alt" href="#/replay">' + esc(t("rn_back")) + "</a></p></div>";
        return;
      }
      var item = L.replayItem(n);
      document.body.setAttribute("data-tier", item.warned_tier);
      main.innerHTML = '<section class="hero rn-hero">' + horizonSvg() + '<div class="wrap"><p><a class="backlink" href="#/replay">\u2190 ' + esc(t("rn_back")) + "</a></p>" +
        '<p class="eyebrow">' + esc(t("rn_eyebrow")) + '</p><h1 class="place">' + esc(t("st_" + station)) + "</h1>" +
        '<div class="rn-banner" role="note"><p class="rn-text"><strong>' + esc(f("rn_banner", { date: longDate(date), place: t("st_" + station) })) + "</strong></p>" +
        '<p class="rn-obs"><span class="rn-obs-l">' + esc(t("rn_observed_label")) + '</span><span class="rn-obs-v">' + esc(L.fmtTemp(n.observed_min_c)) + " \u00B0C</span></p></div>" +
        '<div class="rn-grid"><ul class="outs rn-outs">' + levelRows(n) + "</ul>" +
        '<div class="rn-card">' + summaryHtml(item, false, true) + "</div></div></div></section>";
      window.scrollTo(0, 0);
    }).catch(function () {
      if (token !== state.token) return;
      main.innerHTML = '<div class="wrap body">' + retryHtml("replay_error_title") + "</div>";
    });
  }

  // ---------- Accuracy ----------
  function loadAccuracy() {
    return Promise.all([getJSON("/metrics"), getJSON("/locations")]).then(function (r) {
      if (r[0].status >= 500 || !r[0].data.primary || r[1].status >= 500 || !r[1].data.stations) throw new Error("accuracy");
      return { metrics: r[0].data, locations: r[1].data, seed: false };
    }).catch(function () {
      return loadSeed().then(function (seed) { return { metrics: seed.metrics, locations: seed.locations, seed: seed }; });
    });
  }
  function num(x, d) { return x === undefined || x === null ? "\u2013" : Number(x).toFixed(d); }
  function lowestIndex(vals) { var b = -1; vals.forEach(function (v, i) { if (v !== null && v !== undefined && (b < 0 || v < vals[b])) b = i; }); return b; }

  var METHODS = [["model", "m_model"], ["bias_corrected", "m_bias"], ["raw_jma", "m_raw"]];
  function headlineTable(block) {
    // Rows are measures, columns are methods: four columns fit a phone without sideways scrolling.
    var measures = [["th_mae", function (r) { return r.mae_c; }, 2]].concat(L.TRIGGER_TIERS.map(function (x) {
      return [null, function (r) { return r.tiers[x[0]].brier; }, 4, x[0]];
    }));
    var body = measures.map(function (m) {
      var vals = METHODS.map(function (k) { return m[1](block[k[0]]); }), best = lowestIndex(vals);
      return "<tr><th scope=\"row\">" + (m[3] ? esc(f("th_brier", { tier: t("tier_" + m[3]) })) : esc(t(m[0]))) + "</th>" +
        vals.map(function (v, i) { return "<td" + (i === best ? ' class="best"' : "") + ">" + num(v, m[2]) + (i === best ? " \u2605" : "") + "</td>"; }).join("") + "</tr>";
    }).join("");
    var cover = "<tr><th scope=\"row\">" + esc(t("th_cover")) + "</th>" + METHODS.map(function (k) {
      return "<td>" + (k[0] === "raw_jma" ? "\u2013" : Math.round(block[k[0]].coverage_80 * 100) + "%") + "</td>"; }).join("") + "</tr>";
    return '<div class="tablewrap" tabindex="0" role="group" aria-label="' + esc(t("acc_scroll")) + '"><table><thead><tr><th scope="col"><span class="sr">' + esc(t("th_method")) + "</span></th>" +
      METHODS.map(function (k) { return '<th scope="col">' + esc(t(k[1])) + "</th>"; }).join("") + "</tr></thead><tbody>" + body + cover + "</tbody></table></div>";
  }

  function spellsTable(primary) {
    var rows = "";
    [["all_deployed", "scope_all"], ["without_churu_bikaner", "scope_without"]].forEach(function (sc) {
      var b = primary[sc[0]];
      rows += '<tr class="grp"><th scope="colgroup" colspan="4">' + esc(t(sc[1])) + "</th></tr>";
      L.TRIGGER_TIERS.forEach(function (x) {
        var tm = b.model.tiers[x[0]], tb = b.bias_corrected.tiers[x[0]];
        rows += '<tr><th scope="row" style="' + style(x[0]) + '">' + glyph(x[0]) + esc(t("tier_" + x[0])) + "</th><td>" + tm.spells + "</td><td>" +
          tm.spells_caught + " / " + tm.false_alarm_spells + "</td><td>" + tb.spells_caught + " / " + tb.false_alarm_spells + "</td></tr>";
      });
    });
    return '<div class="tablewrap" tabindex="0" role="group" aria-label="' + esc(t("acc_scroll")) + '"><table><thead><tr><th scope="col">' + esc(t("th_tier")) + '</th><th scope="col">' + esc(t("th_spells")) +
      '</th><th scope="col">' + esc(t("th_model_cf")) + '</th><th scope="col">' + esc(t("th_bias_cf")) + "</th></tr></thead><tbody>" + rows + "</tbody></table></div>";
  }

  function tradeoffTable(block, tier, triggers) {
    var rows = triggers.map(function (g) {
      var key = g.toFixed(2), m = block[tier].model[key], b = block[tier].bias_corrected[key];
      return "<tr" + (Math.abs(g - 0.3) < 1e-9 ? ' class="product"' : "") + '><th scope="row">' + Math.round(g * 100) + "%" + (Math.abs(g - 0.3) < 1e-9 ? " \u25C0 " + esc(t("th_product")) : "") + "</th><td>" + m.caught + " / " + m.missed + " / " + m.false_alarm_spells + "</td><td>" + b.caught + " / " + b.missed + " / " + b.false_alarm_spells + "</td></tr>";
    }).join("");
    var sp = block[tier].model[triggers[0].toFixed(2)].spells;
    return "<p class=\"small\">" + esc(f("tr_spells", { n: sp })) + '</p><div class="tablewrap" tabindex="0" role="group" aria-label="' + esc(t("acc_scroll")) + '"><table><thead><tr><th scope="col">' + esc(t("th_trigger")) + '</th><th scope="col">' + esc(t("m_model")) + '</th><th scope="col">' + esc(t("m_bias")) + "</th></tr></thead><tbody>" + rows + "</tbody></table></div>";
  }

  function tradeoffCard(tr, evalKey, titleKey) {
    var block = tr[evalKey];
    return '<section class="card"><h3>' + esc(t(titleKey)) + "</h3>" +
      L.TRIGGER_TIERS.map(function (x, i) {
        return "<details" + (x[0] === "frost_possible" ? " open" : "") + "><summary style=\"" + style(x[0]) + "\">" + glyph(x[0]) + "<span>" + esc(t("tier_" + x[0])) + " (" + x[1] + "\u00B0)</span></summary>" + tradeoffTable(block, x[0], tr.triggers) + "</details>";
      }).join("") + "</section>";
  }

  function stationEvidenceCard(st) {
    var rows = L.TRIGGER_TIERS.map(function (x) {
      var ev = st.evidence[x[0]], lab = ev && ev.label ? ev.label : "untested";
      var line = lab === "untested" ? t("evidence_untested") : f("ev_counts", { caught: ev.spells_caught, spells: ev.spells, false_alarms: ev.false_alarm_spells });
      return "<li style=\"" + style(x[0]) + "\">" + glyph(x[0]) + "<strong>" + esc(t("tier_" + x[0])) + ":</strong> <span class=\"label " + esc(lab) + " lab-sm\">" + esc(t("label_" + lab)) + "</span>" +
        '<span class="small block">' + esc(line) + "</span></li>";
    }).join("");
    return '<article class="card night"><h3>' + esc(t("st_" + st.id)) + ' <span class="small">' + st.crops.map(function (c) { return esc(t("crop_" + c)); }).join(", ") + '</span></h3><ul class="outs">' + rows + "</ul></article>";
  }

  function limitsHtml() {
    var keys = ["lim_1", "lim_2", "lim_3", "lim_4", "lim_5", "lim_6", "lim_7"];
    return '<section class="card limits-card" aria-labelledby="lim-h"><h2 id="lim-h">' + esc(t("limits_title")) + "</h2><ul class=\"limits\">" +
      keys.map(function (k) { return "<li>" + esc(t(k)) + "</li>"; }).join("") + "</ul></section>";
  }

  // First screen: what the model does well, read from /metrics, with the cost stated in the same row.
  function strengthsHtml(metrics) {
    var g = L.strengths(metrics);
    // A tile with one row per level (model vs bias-corrected JMA); numbers are per level, never summed.
    function levelTile(label, pick, sub, cls) {
      var rows = g.levels.map(function (lv) {
        var c = pick(lv);
        return '<li style="' + style(lv.tier) + '"><span>' + glyph(lv.tier) + esc(t("tier_" + lv.tier)) + '</span><strong>' + esc(f("well_pair", { a: c.model, b: c.bias })) + "</strong></li>";
      }).join("");
      return '<div class="tile' + (cls ? " " + cls : "") + '"><p class="tl">' + esc(label) + '</p><ul class="lv">' + rows + '</ul><p class="ts">' + esc(sub) + "</p></div>";
    }
    function rowsTile(label, head, rows, note) {
      return '<div class="tile"><p class="tl">' + esc(label) + "</p>" + (head ? '<p class="tv">' + esc(head) + "</p>" : "") + '<ul class="lv">' + rows + '</ul><p class="ts">' + esc(note) + "</p></div>";
    }
    // Average error: the headline value, then the three methods, all from /metrics.
    function maeTile() {
      var rows = [["m_model", g.mae.model], ["m_bias", g.mae.bias], ["m_raw", g.mae.raw]].map(function (r) {
        return "<li><span>" + esc(t(r[0])) + "</span><strong>" + esc(num(r[1], 2)) + " \u00B0C</strong></li>";
      }).join("");
      return rowsTile(t("well_mae"), num(g.mae.model, 2) + " \u00B0C", rows, t("well_lower"));
    }
    // Brier score: one row per level, model vs bias-corrected JMA.
    function brierTile() {
      var rows = g.brier.map(function (r) {
        return '<li style="' + style(r.tier) + '"><span>' + glyph(r.tier) + esc(t("tier_" + r.tier)) + "</span><strong>" + esc(f("well_pair", { a: num(r.model, 4), b: num(r.bias, 4) })) + "</strong></li>";
      }).join("");
      return rowsTile(t("well_brier"), "", rows, t("well_brier_sub"));
    }
    var fewerAll = g.levels.every(function (lv) { return lv.caught.model < lv.caught.bias; });
    var fewerAny = g.levels.some(function (lv) { return lv.caught.model < lv.caught.bias; });
    var caughtNote = fewerAll ? t("well_caught_fewer") : fewerAny ? t("well_caught_mixed") : t("well_caught_more");
    return '<section class="card" aria-labelledby="well-h"><h2 id="well-h">' + esc(t("well_title")) + '</h2><p class="small">' + esc(t("well_intro")) + '</p><div class="tiles">' +
      maeTile() + brierTile() +
      levelTile(t("well_fa"), function (lv) { return lv.falseAlarms; }, t("well_scope")) +
      levelTile(t("well_caught"), function (lv) { return lv.caught; }, t("well_scope") + " " + caughtNote, fewerAny ? "cost" : "") +
      "</div></section>";
  }

  function renderAccuracy() {
    var token = ++state.token, main = $("main"), head = pageHead("acc_title", "acc_intro", true);
    setBanner("");
    main.innerHTML = head + '<div class="wrap body"><div class="skeleton" role="status" aria-label="' + esc(t("acc_loading")) + '"></div></div>';
    loadAccuracy().then(function (res) {
      if (token !== state.token) return;
      var m = res.metrics, p = m.primary, finalTitle = f("hl_final_title", { winters: (p.final_test.test_winters || []).join(", ") });
      seedBanner(res.seed);
      main.innerHTML = head + '<div class="wrap body fade"><div class="stack">' +
        strengthsHtml(m) + limitsHtml() +
        '<div class="grid2">' +
        '<section class="card" aria-labelledby="hl-h"><h3 id="hl-h">' + esc(t("hl_lowo_title")) + "</h3><p class=\"small\">" + esc(t("hl_lowo_note")) + "</p>" + headlineTable(p.leave_one_winter_out.all_deployed) + "</section>" +
        '<section class="card"><h3>' + esc(finalTitle) + "</h3><p class=\"small\">" + esc(t("hl_final_note")) + "</p>" + headlineTable(p.final_test.all_deployed) + "</section></div>" +
        '<p class="small">' + esc(t("hl_read")) + "</p>" +
        "<h2>" + esc(t("sp_title")) + '</h2><p class="small">' + esc(t("sp_note")) + "</p>" +
        '<div class="grid2"><section class="card"><h3>' + esc(t("hl_lowo_short")) + "</h3>" + spellsTable(p.leave_one_winter_out) + "</section>" +
        '<section class="card"><h3>' + esc(finalTitle) + "</h3>" + spellsTable(p.final_test) + "</section></div>" +
        '<div class="note warn" role="note">' + esc(t("sp_warn")) + "</div>" +
        '<div class="note warn" role="note"><strong>' + esc(t("tr_title")) + "</strong> " + esc(t("tr_note")) + "</div>" +
        '<div class="grid2">' + tradeoffCard(m.tradeoff_descriptive, "leave_one_winter_out", "hl_lowo_short") + tradeoffCard(m.tradeoff_descriptive, "final_test", "tr_final") + "</div>" +
        "<h2>" + esc(t("ev_stations_title")) + "</h2><p class=\"small\">" + esc(t("ev_stations_note")) + "</p>" +
        '<div class="grid3">' + res.locations.stations.map(stationEvidenceCard).join("") + "</div></div></div>";
    }).catch(function () {
      if (token !== state.token) return;
      main.innerHTML = head + '<div class="wrap body">' + retryHtml("acc_error_title") + "</div>";
    });
  }

  // ---------- About ----------
  function archSvg() {
    function box(x, y, w, h, txt, cls) { return '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="6" class="' + (cls || "nb") + '"/>' +
      '<text x="' + (x + w / 2) + '" y="' + (y + h / 2 + (txt.indexOf("<tspan") >= 0 ? -3 : 4)) + '" text-anchor="middle">' + txt + "</text>"; }
    function arrow(x1, y1, x2, y2) { return '<line x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '" class="ar" marker-end="url(#ah)"/>'; }
    return '<svg class="arch" viewBox="0 0 340 330" role="img" aria-labelledby="arch-t arch-d"><title id="arch-t">' + esc(t("arch_title")) + '</title><desc id="arch-d">' + esc(t("arch_desc")) + "</desc>" +
      '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#14181F"/></marker></defs>' +
      '<text x="6" y="14" class="hd">' + esc(t("arch_night")) + "</text>" +
      box(6, 22, 100, 40, "EventBridge<tspan x=\"56\" dy=\"12\">Scheduler</tspan>") + arrow(106, 42, 126, 42) +
      box(126, 22, 100, 40, "Lambda<tspan x=\"176\" dy=\"12\">forecast</tspan>") + arrow(226, 42, 246, 42) +
      box(246, 22, 88, 40, "DynamoDB", "nb db") +
      arrow(176, 62, 60, 96) + arrow(176, 62, 176, 96) + arrow(176, 62, 292, 96) +
      box(6, 96, 100, 36, "Polly", "nb") + box(126, 96, 100, 36, "S3 audio", "nb db") + box(246, 96, 88, 36, "SNS email", "nb") +
      '<text x="6" y="164" class="hd">' + esc(t("arch_day")) + "</text>" +
      box(6, 172, 100, 40, "Phone<tspan x=\"56\" dy=\"12\">browser</tspan>", "nb ph") + arrow(106, 192, 126, 192) +
      box(126, 172, 100, 40, "API Gateway<tspan x=\"176\" dy=\"12\">HTTP API</tspan>") + arrow(226, 192, 246, 192) +
      box(246, 172, 88, 40, "Lambda<tspan x=\"290\" dy=\"12\">API + site</tspan>") +
      arrow(290, 212, 290, 246) + arrow(250, 212, 200, 246) +
      box(246, 246, 88, 36, "DynamoDB", "nb db") + box(126, 246, 100, 36, "S3 audio", "nb db") +
      '<text x="6" y="304" class="small2">' + esc(t("arch_foot1")) + '</text><text x="6" y="320" class="small2">' + esc(t("arch_foot2")) + "</text></svg>";
  }

  function renderAbout() {
    setBanner("");
    // Two columns of about the same height: the story, audience and credits on the left, the diagram on the right,
    // and the short "built by" card full width underneath.
    $("main").innerHTML = pageHead("about_title", "", false) + '<div class="wrap body fade"><div class="grid2 about">' +
      '<div class="stack"><section class="card"><p class="lead">' + esc(t("about_1")) + "</p><p style=\"margin-top:12px\">" + esc(t("about_2")) + "</p><p style=\"margin-top:12px\">" + esc(t("about_3")) + "</p></section>" +
      '<section class="card"><h3>' + esc(t("about_for_title")) + "</h3><p>" + esc(t("about_for")) + "</p></section>" +
      '<section class="card"><h3>' + esc(t("about_credits_title")) + "</h3><ul class=\"limits\"><li>" + esc(t("cr_openmeteo")) + "</li><li>" + esc(t("cr_era5")) + "</li><li>" + esc(t("cr_noaa")) + "</li></ul></section></div>" +
      '<div class="stack"><section class="card"><h3>' + esc(t("about_how_title")) + "</h3><p>" + esc(t("about_how")) + "</p>" + archSvg() + "</section></div>" +
      '<section class="card span2"><p><strong>' + esc(t("built_by")) + "</strong></p><p class=\"small\" style=\"margin-top:6px\">" + esc(t("draft_note")) + "</p><p class=\"small\" style=\"margin-top:6px\">" + esc(t("not_official")) + "</p>" +
      '<p class="small" id="about-model" style="margin-top:6px" hidden></p></section>' +
      "</div></div>";
    // Small print: the model version, as reported with the selected place's forecast (nothing shown if it cannot be read).
    getForecast(state.station).then(function (res) {
      var el = $("about-model");
      if (el && res.item && res.item.model_version) { el.textContent = f("model_line", { model: res.item.model_version }); el.hidden = false; }
    }, function () {});
  }

  // ---------- routing and events ----------
  function render() {
    setChrome();
    if (state.audio) { state.audio.pause(); state.audio = null; }
    if (state.route === "tonight") renderTonight();
    else if (state.route === "replay" && state.night) renderNight(state.night[0], state.night[1]);
    else if (state.route === "replay") renderReplay();
    else if (state.route === "accuracy") renderAccuracy();
    else renderAbout();
  }
  function route() {
    var r = (location.hash.replace(/^#\/?/, "") || "tonight");
    var m = /^replay\/night\/([a-z]+)\/(\d{4}-\d{2}-\d{2})$/.exec(r);
    state.night = m && L.STATIONS.indexOf(m[1]) >= 0 ? [m[1], m[2]] : null;
    state.route = pick(state.night ? "replay" : r, ROUTES, "tonight");
    render();
  }

  function playAudio(btn) {
    var status = $("audio-status");
    if (state.audio) { state.audio.pause(); state.audio = null; }
    var wasOn = btn.getAttribute("aria-pressed") === "true";
    Array.prototype.forEach.call(document.querySelectorAll("[data-audio]"), function (b) { b.setAttribute("aria-pressed", "false"); });
    if (wasOn) { status.textContent = ""; return; }
    btn.setAttribute("aria-pressed", "true");
    status.textContent = t("audio_loading");
    var a = new Audio(API + btn.getAttribute("data-url"));
    state.audio = a;
    a.addEventListener("playing", function () { status.textContent = ""; });
    a.addEventListener("ended", function () { btn.setAttribute("aria-pressed", "false"); });
    a.addEventListener("error", function () { btn.setAttribute("aria-pressed", "false"); status.textContent = t("audio_error"); });
    a.play().catch(function () { btn.setAttribute("aria-pressed", "false"); status.textContent = t("audio_error"); });
  }

  function choose(el) {
    state.refocus = el.closest("#map-slot") ? "#map-slot " : ".stations ";
    state.station = el.getAttribute("data-station"); store("station", state.station);
    if (state.audio) { state.audio.pause(); state.audio = null; }
    renderTonight();
  }
  document.addEventListener("click", function (e) {
    var st = e.target.closest("[data-station]");
    if (st) { choose(st); return; }
    var el = e.target.closest("button");
    if (!el) return;
    if (el.hasAttribute("data-lang")) {
      state.lang = el.getAttribute("data-lang"); store("lang", state.lang); render();
    } else if (el.id === "retry") { state.cache = {}; locationsPromise = null; render(); }
    else if (el.hasAttribute("data-audio")) playAudio(el);
  });
  document.addEventListener("keydown", function (e) {
    var st = e.target.closest && e.target.closest("#map-slot [data-station]");
    if (st && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); choose(st); }
  });
  window.addEventListener("hashchange", route);
  route();
})();
