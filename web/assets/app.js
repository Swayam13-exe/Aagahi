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
    document.title = t("app_name") + " \u2013 " + t("nav_" + state.route);
    $("tagline").textContent = t("tagline");
    $("skip").textContent = t("skip");
    $("langs").setAttribute("aria-label", t("lang_label"));
    Array.prototype.forEach.call(document.querySelectorAll("#langs button"), function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-lang") === state.lang));
    });
    Array.prototype.forEach.call(document.querySelectorAll("#tabs a"), function (a) {
      var r = a.getAttribute("data-route");
      a.querySelector("span").textContent = t("nav_" + r);
      if (r === state.route) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    $("credits").textContent = t("credits");
    $("not-official").textContent = t("not_official");
  }

  function setBanner(html) { $("banner").innerHTML = html || ""; }

  // ---------- Tonight ----------
  function tierName(tier, withEnglish) {
    var name = esc(t("tier_" + tier));
    if (withEnglish && state.lang !== "en") name += '<span class="en" lang="en">' + esc(S.en["tier_" + tier]) + "</span>";
    return name;
  }
  function style(tier) { return "--tc:" + L.TIER_STYLE[tier].color; }
  function glyph(tier) { return '<span class="g" aria-hidden="true">' + L.TIER_STYLE[tier].glyph + "</span>"; }

  function pickerHtml() {
    return '<div class="stations" role="radiogroup" aria-label="' + esc(t("station_label")) + '">' +
      L.STATIONS.map(function (id) {
        var on = id === state.station;
        return '<button type="button" role="radio" aria-checked="' + on + '" data-station="' + id + '">' +
          esc(t("st_" + id)) + "</button>";
      }).join("") + "</div>";
  }

  function bandSvg(item) {
    var W = 340, X0 = 12, X1 = 328, y = function (t0) { return X0 + (X1 - X0) * L.scalePct(t0) / 100; };
    var lo = item.interval_80_c[0], hi = item.interval_80_c[1], med = item.median_c;
    var s = '<svg class="band" viewBox="0 0 ' + W + ' 150" role="img" aria-label="' +
      esc(t("band_title") + ": " + L.fmtTemp(lo) + " \u2013 " + L.fmtTemp(hi) + " \u00B0C, " + t("band_median") + " " + L.fmtTemp(med) + " \u00B0C") + '">';
    // tier lines: 6, 4 and 2 \u00B0C, each with its shape and value
    L.TRIGGER_TIERS.forEach(function (tt) {
      var x = y(tt[1]), c = L.TIER_STYLE[tt[0]];
      s += '<line x1="' + x + '" x2="' + x + '" y1="30" y2="112" stroke="' + c.color + '" stroke-width="4" stroke-dasharray="7 4"/>' +
           '<text x="' + x + '" y="22" text-anchor="middle" fill="' + c.color + '" stroke="#14181F" stroke-width=".8" style="paint-order:stroke;font-size:18px">' + c.glyph + "</text>" +
           '<text x="' + x + '" y="12" text-anchor="middle" style="font-size:12px;font-weight:700">' + tt[1] + "\u00B0</text>";
    });
    // 80% band and the most likely value
    s += '<rect class="rng" x="' + y(lo) + '" y="52" width="' + Math.max(3, y(hi) - y(lo)) + '" height="44"/>' +
         '<line class="rng-edge" x1="' + y(lo) + '" x2="' + y(lo) + '" y1="48" y2="100"/>' +
         '<line class="rng-edge" x1="' + y(hi) + '" x2="' + y(hi) + '" y1="48" y2="100"/>' +
         '<circle class="med" cx="' + y(med) + '" cy="74" r="12"/>';
    // axis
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
      var p = item.probabilities[tt[0]], reached = p >= 0.3;
      return '<li style="' + style(tt[0]) + '"><div class="row"><span>' + glyph(tt[0]) +
        esc(f("chance_row", { temp: tt[1] + " \u00B0C" })) + " \u00B7 " + esc(t("tier_" + tt[0])) + "</span><span>" +
        L.pct(p) + "%" + "</span></div>" +
        '<div class="track" role="img" aria-label="' + esc(t("tier_" + tt[0]) + " " + L.pct(p) + "%") + '"><div class="fill" style="width:' + L.pct(p) +
        '%"></div><div class="trigger" style="left:30%"></div></div></li>';
    }).join("") + '</ul><p class="small" style="margin-top:.6rem">' + esc(f("trigger_note", { trigger: 30 })) + "</p>";
  }

  function forecastBody(item) {
    var months = t("months");
    return headlineHtml(item) + evidenceLine(item) +
      '<p class="airline">' + esc(t("air_line")) + "</p>" +
      '<p class="kicker" style="margin-top:1rem">' + esc(t("median_label")) + '</p><p class="temp-big">' + esc(L.fmtTemp(item.median_c)) + " \u00B0C</p>" +
      '<p class="small">' + esc(f("range_label", { low: L.fmtTemp(item.interval_80_c[0]) + " \u00B0C", high: L.fmtTemp(item.interval_80_c[1]) + " \u00B0C" })) + "</p>" +
      bandSvg(item) +
      '<h3 style="margin-top:1rem">' + esc(t("chances_title")) + "</h3>" + chancesHtml(item) +
      '<p class="small" style="margin-top:.8rem">' + esc(f("issued", { issued: L.fmtIssued(item.issued_at, months) })) + "</p>";
  }

  function headlineHtml(item) {
    var months = t("months"), tier = item.warned_tier;
    var why = tier === "safe" ? f("no_warning", { trigger: 30 })
      : f("warned_for", { pct: L.pct(item.probabilities[tier]), temp: L.TRIGGER_TIERS.filter(function (x) { return x[0] === tier; })[0][1] });
    return '<p class="kicker">' + esc(f("morning_of", { date: L.fmtDate(item.forecast_date, months) })) + "</p>" +
      '<div class="tier" style="' + style(tier) + '"><span class="glyph" aria-hidden="true">' + L.TIER_STYLE[tier].glyph +
      '</span><h2 class="name" style="margin:0">' + tierName(tier, true) + '</h2><p class="why">' + esc(why) + "</p></div>";
  }

  // The one compact line under the warning block. The counts appear here and nowhere else.
  function evidenceLine(item) {
    var et = L.evidenceTier(item), ev = item.evidence[et];
    return '<p class="evline" style="' + style(et) + '">' + glyph(et) + esc(L.evidenceSentence(ev, t("st_" + item.location), t)) + "</p>";
  }

  // Lower on the page: what the labels mean and the other levels at this place (no counts repeated).
  function evidenceHtml(item) {
    var et = L.evidenceTier(item), ev = item.evidence[et];
    var others = L.TIERS.slice(1).filter(function (x) { return x !== et; }).map(function (x) {
      var e = item.evidence[x];
      return '<li style="' + style(x) + '">' + glyph(x) + esc(t("tier_" + x)) + ": <strong>" + esc(t("label_" + e.label)) + "</strong></li>";
    }).join("");
    return '<section class="card" aria-labelledby="ev-h"><h2 id="ev-h">' + esc(t("evidence_title")) + "</h2>" +
      '<p class="small" style="font-size:.9rem">' + esc(t("meaning_" + ev.label)) + "</p>" +
      '<h3 style="margin-top:.8rem">' + esc(t("evidence_other")) + '</h3><ul class="small" style="margin:0;padding-left:0;list-style:none">' + others + "</ul></section>";
  }

  function audioHtml(item) {
    var ok = item.audio_status === "ok" && item.audio_urls && (item.audio_urls.hi || item.audio_urls.en);
    var h = '<section class="card" aria-labelledby="au-h"><h2 id="au-h">' + esc(t("audio_title")) + "</h2>";
    if (ok) {
      h += '<div class="row-btns">' + ["hi", "en"].filter(function (l) { return item.audio_urls[l]; }).map(function (l) {
        return '<button type="button" class="btn alt" aria-pressed="false" data-audio="' + l + '" data-url="' + esc(item.audio_urls[l]) + '">' +
          esc(f("audio_play", { language: t("audio_" + l) })) + "</button>";
      }).join("") + '</div><p class="small" id="audio-status" role="status"></p>';
    } else {
      h += '<p class="small">' + esc(t("audio_missing")) + "</p>";
    }
    if (state.lang === "gu") h += '<p class="small" style="margin-top:.4rem">' + esc(t("audio_gu_note")) + "</p>";
    return h + "</section>";
  }

  function currentHtml(item) {
    var crops = (item.crops || []).map(function (c) { return '<span class="chip">' + esc(t("crop_" + c)) + "</span>"; }).join("");
    var warm = L.WARM_NOTE_STATIONS.indexOf(item.location) >= 0
      ? '<div class="note warn" role="note"><strong>' + esc(t("warm_note_title")) + "</strong><br>" + esc(t("warm_note")) + "</div>" : "";
    return '<section class="card" aria-label="' + esc(t("nav_tonight")) + '">' + forecastBody(item) + "</section>" + warm +
      '<section class="card" aria-labelledby="ad-h"><h2 id="ad-h">' + esc(t("action_title")) + "</h2>" +
      '<p class="advisory action" lang="' + state.lang + '">' + esc(t("action_" + item.warned_tier)) + "</p>" +
      '<p style="margin-top:.5rem"><strong>' + esc(t("safe_note")) + "</strong></p>" +
      '<h3 style="margin-top:.8rem">' + esc(t("crops_title")) + "</h3><div>" + crops + "</div>" +
      '<p class="small">' + esc(t("crops_note")) + "</p>" +
      '<details style="margin-top:.6rem"><summary>' + esc(t("full_advisory")) + '</summary><p class="advisory" lang="' + state.lang + '">' +
      esc(item.advisory[state.lang] || item.advisory.en) + "</p></details></section>" +
      audioHtml(item) + evidenceHtml(item) +
      '<section class="card" aria-labelledby="cv-h"><h2 id="cv-h">' + esc(t("caveat_title")) + "</h2>" +
      "<p>" + esc(t("caveat")) + "</p></section>" +
      (state.lang !== "en" ? '<p class="small">' + esc(t("draft_note")) + "</p>" : "") +
      '<p class="small">' + esc(f("model_line", { model: item.model_version })) + "</p>";
  }

  // A stale or missing forecast: say so, show no tier or number as current.
  function problemHtml(kind, item, station) {
    var months = t("months"), name = t("st_" + station);
    if (kind === "missing") {
      return '<div class="alert" role="alert"><h2>' + esc(t("missing_title")) + "</h2><p>" + esc(f("missing_body", { station: name })) + "</p></div>";
    }
    var h = '<div class="alert" role="alert"><h2>' + esc(t("stale_title")) + "</h2><p>" +
      esc(f("stale_body", { station: name, issued: L.fmtIssued(item.issued_at, months), date: L.fmtDate(item.forecast_date, months) })) +
      "</p>" + (item.freshness_note ? '<p class="small" style="margin-top:.4rem">' + esc(item.freshness_note) + "</p>" : "") + "</div>";
    h += '<details class="card"><summary>' + esc(t("stale_show")) + '</summary><p><span class="label untested">' + esc(t("stale_label")) +
      '</span></p><div class="ghost">' + forecastBody(item) + "</div></details>";
    return h;
  }

  function errorHtml() {
    return '<div class="alert" role="alert"><h2>' + esc(t("error_title")) + "</h2><p>" + esc(t("error_body")) +
      '</p><div class="row-btns"><button type="button" class="btn" id="retry">' + esc(t("retry")) + "</button></div></div>";
  }

  function renderTonight() {
    var token = ++state.token, main = $("main");
    main.innerHTML = '<div class="stack">' + pickerHtml() + '<div class="skeleton" role="status" aria-label="' + esc(t("loading")) + '"></div></div>';
    loadForecast(state.station).then(function (res) {
      if (token !== state.token) return;
      var kind = L.viewState(res.item, res.status), body;
      if (res.seed) setBanner('<div class="banner" role="status"><strong>' + esc(f("seed_banner", {
        when: L.fmtIssued(res.seed.generated_at, t("months")) })) + "</strong></div>");
      else setBanner("");
      if (kind === "current") body = (res.seed ? '<p><span class="label untested">' + esc(t("sample_label")) + "</span></p>" : "") + currentHtml(res.item);
      else body = problemHtml(kind, res.item, state.station);
      main.innerHTML = '<div class="stack">' + pickerHtml() + body + "</div>";
    }).catch(function () {
      if (token !== state.token) return;
      setBanner("");
      main.innerHTML = '<div class="stack">' + pickerHtml() + errorHtml() + "</div>";
    });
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

  function nightCard(n) {
    var rows = Object.keys(L.TIER_OF_NAME).map(function (name) {
      var tier = L.TIER_OF_NAME[name], word = L.outcomeWord(n.outcome[name]);
      return '<li style="' + style(tier) + '" class="out ' + word + '"><span class="ico" aria-hidden="true">' + ICON[word] + "</span> " +
        glyph(tier) + "<strong>" + esc(t("tier_" + tier)) + ":</strong> " + esc(t("out_" + word)) +
        ' <span class="small">(' + esc(t("out_" + word + "_long")) + ")</span></li>";
    }).join("");
    return '<article class="card night"><h3>' + esc(t("st_" + n.station)) + " \u00B7 " + esc(longDate(n.target_date)) + "</h3>" +
      '<p class="small" lang="en">' + esc(n.why) + " (" + esc(n.evaluation === "lowo" ? S.en.ev_held : S.en.ev_final) + ")</p>" +
      "<p>" + esc(f("night_forecast", { median: L.fmtTemp(n.forecast.median_c), low: L.fmtTemp(n.forecast.interval_80_c[0]), high: L.fmtTemp(n.forecast.interval_80_c[1]) })) + "</p>" +
      "<p><strong>" + esc(f("night_observed", { observed: L.fmtTemp(n.observed_min_c) })) + "</strong></p>" +
      '<ul class="outs">' + rows + "</ul></article>";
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
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var labels = nights.map(function (n) { return [t("st_" + n.station), L.shortDate(n.target_date)]; });
    var lines = L.TRIGGER_TIERS.map(function (x) {
      return { type: "line", label: t("tier_" + x[0]), data: nights.map(function () { return x[1]; }), borderColor: L.TIER_STYLE[x[0]].color,
               borderDash: [6, 4], borderWidth: 3, pointRadius: 0, order: 5 };
    });
    chart = new window.Chart(canvas.getContext("2d"), {
      data: { labels: labels, datasets: [
        { type: "bar", label: t("lg_band"), data: nights.map(function (n) { return n.forecast.interval_80_c; }), backgroundColor: "rgba(27,42,89,.25)",
          borderColor: "#1B2A59", borderWidth: 2, barPercentage: 0.45, order: 4 },
        { type: "line", label: t("lg_median"), data: nights.map(function (n) { return n.forecast.median_c; }), showLine: false, pointStyle: "circle",
          pointRadius: 7, backgroundColor: "#1B2A59", borderColor: "#FFFFFF", pointBorderWidth: 2, order: 2 },
        { type: "line", label: t("lg_observed"), data: nights.map(function (n) { return n.observed_min_c; }), showLine: false, pointStyle: "rectRot",
          pointRadius: 9, backgroundColor: "#D9622B", borderColor: "#14181F", pointBorderWidth: 2, order: 1 }
      ].concat(lines) },
      options: { responsive: true, maintainAspectRatio: false, animation: reduce ? false : { duration: 300 },
        plugins: { legend: { display: false } },
        scales: { y: { title: { display: true, text: "\u00B0C" }, suggestedMin: -6, suggestedMax: 12, grid: { color: "#D8D2C2" } },
                  x: { ticks: { font: { size: 10 }, maxRotation: 0 }, grid: { display: false } } } }
    });
  }

  function renderReplay() {
    var token = ++state.token, main = $("main");
    setBanner("");
    main.innerHTML = '<div class="stack"><h2>' + esc(t("replay_title")) + '</h2><div class="skeleton" role="status" aria-label="' + esc(t("replay_loading")) + '"></div></div>';
    loadReplay().then(function (res) {
      if (token !== state.token) return;
      var data = res.data, nights = L.sortNights(data.nights);
      if (res.seed) setBanner('<div class="banner" role="status"><strong>' + esc(f("seed_banner", { when: L.fmtIssued(res.seed.generated_at, t("months")) })) + "</strong></div>");
      main.innerHTML = '<div class="stack"><h2>' + esc(t("replay_title")) + "</h2><p>" + esc(t("replay_intro")) + "</p>" +
        '<section class="card" aria-labelledby="ch-h"><h3 id="ch-h">' + esc(t("chart_title")) + '</h3><p class="small">' + esc(t("chart_scroll")) + "</p>" +
        '<div class="chartscroll" id="chart-wrap" tabindex="0" role="group" aria-label="' + esc(t("chart_alt")) + '"><div class="chartbox"><canvas id="replay-chart" aria-label="' + esc(t("chart_alt")) + '" role="img"></canvas></div></div>' +
        legendHtml() + "</section>" + captionHtml(data, nights) +
        nights.map(nightCard).join("") +
        '<details class="card"><summary>' + esc(t("rule_title")) + '</summary><pre class="rule" lang="en">' + esc(data.rule) + "</pre></details></div>";
      loadChartLib().then(function () { if (token === state.token) drawChart(nights); }, function () { if (token === state.token) drawChart(nights); });
    }).catch(function () {
      if (token !== state.token) return;
      main.innerHTML = '<div class="stack"><h2>' + esc(t("replay_title")) + "</h2>" + '<div class="alert" role="alert"><h2>' + esc(t("replay_error_title")) + "</h2><p>" + esc(t("error_body")) +
        '</p><div class="row-btns"><button type="button" class="btn" id="retry">' + esc(t("retry")) + "</button></div></div></div>";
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
    return '<section class="card" aria-labelledby="lim-h"><h2 id="lim-h">' + esc(t("limits_title")) + "</h2><ul class=\"limits\">" +
      keys.map(function (k) { return "<li>" + esc(t(k)) + "</li>"; }).join("") + "</ul></section>";
  }

  function renderAccuracy() {
    var token = ++state.token, main = $("main");
    setBanner("");
    main.innerHTML = '<div class="stack"><h2>' + esc(t("acc_title")) + '</h2><div class="skeleton" role="status" aria-label="' + esc(t("acc_loading")) + '"></div></div>';
    loadAccuracy().then(function (res) {
      if (token !== state.token) return;
      var m = res.metrics, p = m.primary;
      if (res.seed) setBanner('<div class="banner" role="status"><strong>' + esc(f("seed_banner", { when: L.fmtIssued(res.seed.generated_at, t("months")) })) + "</strong></div>");
      main.innerHTML = '<div class="stack"><h2>' + esc(t("acc_title")) + "</h2><p>" + esc(t("acc_intro")) + "</p>" +
        limitsHtml() +
        '<section class="card" aria-labelledby="hl-h"><h3 id="hl-h">' + esc(t("hl_lowo_title")) + "</h3><p class=\"small\">" + esc(t("hl_lowo_note")) + "</p>" + headlineTable(p.leave_one_winter_out.all_deployed) + "<p class=\"small\">" + esc(t("hl_read")) + "</p></section>" +
        '<section class="card"><h3>' + esc(f("hl_final_title", { winters: (p.final_test.test_winters || []).join(", ") })) + "</h3><p class=\"small\">" + esc(t("hl_final_note")) + "</p>" + headlineTable(p.final_test.all_deployed) + "</section>" +
        '<section class="card"><h3>' + esc(t("sp_title")) + "</h3><p class=\"small\">" + esc(t("sp_note")) + "</p><h4>" + esc(t("hl_lowo_short")) + "</h4>" + spellsTable(p.leave_one_winter_out) +
        "<h4>" + esc(f("hl_final_title", { winters: (p.final_test.test_winters || []).join(", ") })) + "</h4>" + spellsTable(p.final_test) + '<p class="small">' + esc(t("sp_warn")) + "</p></section>" +
        '<div class="note warn"><strong>' + esc(t("tr_title")) + "</strong> " + esc(t("tr_note")) + "</div>" +
        tradeoffCard(m.tradeoff_descriptive, "leave_one_winter_out", "hl_lowo_short") + tradeoffCard(m.tradeoff_descriptive, "final_test", "tr_final") +
        "<h2>" + esc(t("ev_stations_title")) + "</h2><p class=\"small\">" + esc(t("ev_stations_note")) + "</p>" +
        res.locations.stations.map(stationEvidenceCard).join("") + "</div>";
    }).catch(function () {
      if (token !== state.token) return;
      main.innerHTML = '<div class="stack"><h2>' + esc(t("acc_title")) + "</h2>" + '<div class="alert" role="alert"><h2>' + esc(t("acc_error_title")) + "</h2><p>" + esc(t("error_body")) +
        '</p><div class="row-btns"><button type="button" class="btn" id="retry">' + esc(t("retry")) + "</button></div></div></div>";
    });
  }

  // ---------- About ----------
  function archSvg() {
    function box(x, y, w, h, txt, cls) { return '<rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="6" class="' + (cls || "nb") + '"/>' +
      '<text x="' + (x + w / 2) + '" y="' + (y + h / 2 + 4) + '" text-anchor="middle">' + txt + "</text>"; }
    function arrow(x1, y1, x2, y2) { return '<line x1="' + x1 + '" y1="' + y1 + '" x2="' + x2 + '" y2="' + y2 + '" class="ar" marker-end="url(#ah)"/>'; }
    return '<svg class="arch" viewBox="0 0 340 330" role="img" aria-labelledby="arch-t arch-d"><title id="arch-t">' + esc(t("arch_title")) + '</title><desc id="arch-d">' + esc(t("arch_desc")) + "</desc>" +
      '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="#14181F"/></marker></defs>' +
      '<text x="6" y="14" class="hd">' + esc(t("arch_night")) + "</text>" +
      box(6, 22, 100, 40, "EventBridge<tspan x=\"56\" dy=\"13\">Scheduler</tspan>") + arrow(106, 42, 126, 42) +
      box(126, 22, 100, 40, "Lambda<tspan x=\"176\" dy=\"13\">forecast</tspan>") + arrow(226, 42, 246, 42) +
      box(246, 22, 88, 40, "DynamoDB", "nb db") +
      arrow(176, 62, 60, 96) + arrow(176, 62, 176, 96) + arrow(176, 62, 292, 96) +
      box(6, 96, 100, 36, "Polly", "nb") + box(126, 96, 100, 36, "S3 audio", "nb db") + box(246, 96, 88, 36, "SNS email", "nb") +
      '<text x="6" y="164" class="hd">' + esc(t("arch_day")) + "</text>" +
      box(6, 172, 100, 40, "Phone<tspan x=\"56\" dy=\"13\">browser</tspan>", "nb ph") + arrow(106, 192, 126, 192) +
      box(126, 172, 100, 40, "API Gateway<tspan x=\"176\" dy=\"13\">HTTP API</tspan>") + arrow(226, 192, 246, 192) +
      box(246, 172, 88, 40, "Lambda<tspan x=\"290\" dy=\"13\">API + site</tspan>") +
      arrow(290, 212, 290, 246) + arrow(250, 212, 200, 246) +
      box(246, 246, 88, 36, "DynamoDB", "nb db") + box(126, 246, 100, 36, "S3 audio", "nb db") +
      '<text x="6" y="304" class="small2">' + esc(t("arch_foot1")) + '</text><text x="6" y="320" class="small2">' + esc(t("arch_foot2")) + "</text></svg>";
  }

  function renderAbout() {
    setBanner("");
    $("main").innerHTML = '<div class="stack"><h2>' + esc(t("about_title")) + "</h2>" +
      '<section class="card"><p>' + esc(t("about_1")) + "</p><p style=\"margin-top:.6rem\">" + esc(t("about_2")) + "</p><p style=\"margin-top:.6rem\">" + esc(t("about_3")) + "</p></section>" +
      '<section class="card"><h3>' + esc(t("about_for_title")) + "</h3><p>" + esc(t("about_for")) + "</p></section>" +
      '<section class="card"><h3>' + esc(t("about_how_title")) + "</h3><p>" + esc(t("about_how")) + "</p>" + archSvg() + "</section>" +
      '<section class="card"><h3>' + esc(t("about_credits_title")) + "</h3><ul class=\"limits\"><li>" + esc(t("cr_openmeteo")) + "</li><li>" + esc(t("cr_era5")) + "</li><li>" + esc(t("cr_noaa")) + "</li></ul></section>" +
      '<section class="card"><p><strong>' + esc(t("built_by")) + "</strong></p><p class=\"small\" style=\"margin-top:.4rem\">" + esc(t("draft_note")) + "</p><p class=\"small\" style=\"margin-top:.4rem\">" + esc(t("not_official")) + "</p></section></div>";
  }

  // ---------- routing and events ----------
  function render() {
    setChrome();
    if (state.audio) { state.audio.pause(); state.audio = null; }
    if (state.route === "tonight") renderTonight();
    else if (state.route === "replay") renderReplay();
    else if (state.route === "accuracy") renderAccuracy();
    else renderAbout();
  }
  function route() {
    var r = (location.hash.replace(/^#\/?/, "") || "tonight");
    state.route = pick(r, ROUTES, "tonight");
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

  document.addEventListener("click", function (e) {
    var el = e.target.closest("button");
    if (!el) return;
    if (el.hasAttribute("data-lang")) {
      state.lang = el.getAttribute("data-lang"); store("lang", state.lang); render();
    } else if (el.hasAttribute("data-station")) {
      state.station = el.getAttribute("data-station"); store("station", state.station); renderTonight();
    } else if (el.id === "retry") render();
    else if (el.hasAttribute("data-audio")) playAudio(el);
  });
  window.addEventListener("hashchange", route);
  route();
})();
