// SPARQL pretty-printing for the explorer: only the white space between tokens changes (one block per brace, one triple
// pattern per line, the clauses on their own lines, one row of a VALUES block per line), and tokens are highlighted.
(function (root) {
  "use strict";
  var RULES = [
    ["ws", /\s+/y],
    ["str", /"""[\s\S]*?"""|'''[\s\S]*?'''|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'/y],
    ["lang", /@[A-Za-z]+(?:-[A-Za-z0-9]+)*/y],
    ["iri", /<[^<>"{}|^`\\\s]*>/y],
    ["com", /#[^\n]*/y],
    ["var", /[?$][A-Za-z0-9_·À-￿]+/y],
    ["num", /(?:\d*\.\d+|\d+)(?:[eE][+-]?\d+)?/y],
    ["pname", /(?:[A-Za-zÀ-￿][\w\-.·À-￿]*)?:(?:[\w\-.:%·À-￿]|\\.)*/y],
    ["word", /[A-Za-z_][A-Za-z0-9_]*/y],
    ["punct", /\^\^|&&|\|\||!=|<=|>=|[{}()\[\];,.=<>!+\-*\/|^]/y]
  ];
  var CLAUSES = /^(SELECT|CONSTRUCT|ASK|DESCRIBE|WHERE|FROM|PREFIX|BASE|OPTIONAL|UNION|MINUS|FILTER|BIND|VALUES|SERVICE|GRAPH|GROUP|ORDER|HAVING|LIMIT|OFFSET)$/i;
  var SPACED = /^(SELECT|WHERE|FILTER|BIND|VALUES|BY|HAVING|AS|IN|NOT|EXISTS|DISTINCT|REDUCED|CONSTRUCT|DESCRIBE|ASK|AND|OR)$/i;
  var KEYWORDS = /^(SELECT|CONSTRUCT|ASK|DESCRIBE|WHERE|FROM|NAMED|PREFIX|BASE|DISTINCT|REDUCED|OPTIONAL|UNION|MINUS|FILTER|BIND|VALUES|SERVICE|SILENT|GRAPH|GROUP|BY|ORDER|ASC|DESC|HAVING|LIMIT|OFFSET|AS|NOT|EXISTS|IN|UNDEF|a|true|false|COUNT|SUM|MIN|MAX|AVG|SAMPLE|GROUP_CONCAT|SEPARATOR|STR|LANG|LANGMATCHES|DATATYPE|BOUND|IRI|URI|BNODE|RAND|ABS|CEIL|FLOOR|ROUND|CONCAT|STRLEN|UCASE|LCASE|ENCODE_FOR_URI|CONTAINS|STRSTARTS|STRENDS|STRBEFORE|STRAFTER|YEAR|MONTH|DAY|HOURS|MINUTES|SECONDS|TIMEZONE|TZ|NOW|UUID|STRUUID|MD5|SHA1|SHA256|SHA384|SHA512|COALESCE|IF|STRLANG|STRDT|sameTerm|isIRI|isURI|isBLANK|isLITERAL|isNUMERIC|REGEX|SUBSTR|REPLACE)$/i;

  function tokenize(text) {
    var out = [], i = 0;
    while (i < text.length) {
      var hit = null;
      for (var k = 0; k < RULES.length && !hit; k++) {
        var re = RULES[k][1];
        re.lastIndex = i;
        var m = re.exec(text);
        if (m && m[0].length) { hit = [RULES[k][0], m[0]]; }
      }
      if (!hit) { hit = ["other", text[i]]; }
      if (hit[0] === "pname" && /\.$/.test(hit[1])) { hit[1] = hit[1].replace(/\.+$/, ""); }  // "foaf:name." ends a triple
      if (hit[0] === "pname" && !hit[1]) { hit = ["punct", ":"]; }
      out.push(hit);
      i += hit[1].length;
    }
    return out;
  }

  function isTerm(t) { return t[0] === "iri" || t[0] === "str" || t[0] === "num" || t[0] === "pname" || t[0] === "var" || (t[0] === "word" && /^(UNDEF|true|false|a)$/i.test(t[1])); }

  // Returns lines of tokens: [{indent, tokens: [[type, text, spaceBefore]]}]
  function layout(text) {
    var toks = tokenize(text).filter(function (t) { return t[0] !== "ws"; });
    var lines = [], line = null, indent = 0, parens = 0, cont = false, valuesNext = false, blocks = [], after = false;
    function nl() { if (line && line.tokens.length) { lines.push(line); } line = null; }
    function put(t, space) {
      if (!line) { line = {indent: indent + (cont ? 1 : 0), tokens: []}; space = false; }
      line.tokens.push([t[0], t[1], space]);
    }
    var prev = null;
    toks.forEach(function (t) {
      var x = t[1], upper = x.toUpperCase(), inValues = blocks.length && blocks[blocks.length - 1] && parens === 0;
      if (after && !(t[0] === "punct" && /^[.,;)]$/.test(x))) { nl(); }
      after = false;
      if (t[0] === "com") { nl(); put(t, false); nl(); prev = t; return; }
      if (t[0] === "punct" && x === "{") {
        put(t, true); blocks.push(valuesNext); valuesNext = false; indent++; cont = false; nl(); prev = t; return;
      }
      if (t[0] === "punct" && x === "}") {
        nl(); indent = Math.max(0, indent - 1); blocks.pop(); cont = false; put(t, false); after = true; prev = t; return;
      }
      if (t[0] === "punct" && x === "." && parens === 0) { put(t, true); nl(); cont = false; prev = t; return; }
      if (t[0] === "punct" && x === ";" && parens === 0) { put(t, true); nl(); cont = true; prev = t; return; }
      if (t[0] === "word" && CLAUSES.test(x) && parens === 0) {
        if (!(upper === "WHERE" && prev && prev[0] === "word" && /^(SELECT|CONSTRUCT|DESCRIBE)$/i.test(prev[1]))) { nl(); }
        cont = false;
        if (upper === "VALUES") { valuesNext = true; }
      }
      if (inValues && (x === "(" || isTerm(t))) { nl(); }
      var space = true;
      if (prev && prev[0] === "punct" && (prev[1] === "(" || prev[1] === "^^" || prev[1] === "!")) { space = false; }
      if (t[0] === "punct" && /^[),]$/.test(x)) { space = false; }
      if (t[0] === "punct" && x === "^^") { space = false; }
      if (t[0] === "lang") { space = false; }
      if (t[0] === "punct" && x === "(" && prev && (prev[0] === "word" || prev[0] === "pname" || prev[0] === "iri") && !SPACED.test(prev[1])) { space = false; }
      if (t[0] === "punct" && x === "(") { parens++; }
      if (t[0] === "punct" && x === ")") { parens = Math.max(0, parens - 1); }
      put(t, space);
      prev = t;
    });
    nl();
    return lines;
  }

  function esc(s) { return s.replace(/[&<>]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]; }); }
  function cls(t) {
    if (t[0] === "word" && KEYWORDS.test(t[1])) { return "kw"; }
    return {"var": "var", "iri": "iri", "pname": "pn", "str": "str", "lang": "str", "num": "num", "com": "com"}[t[0]] || "";
  }
  function render(lines, html) {
    return lines.map(function (l) {
      var s = new Array(l.indent + 1).join("  ");
      l.tokens.forEach(function (t) {
        var c = html ? cls(t) : "";
        s += (t[2] ? " " : "") + (c ? '<span class="sx-' + c + '">' + esc(t[1]) + "</span>" : html ? esc(t[1]) : t[1]);
      });
      return s;
    }).join("\n");
  }
  root.SERVAL_SPARQL = {
    tokenize: tokenize,
    format: function (text) { return render(layout(text), false); },
    highlight: function (text) { return render(layout(text), true); }
  };
}(typeof window !== "undefined" ? window : globalThis));

// SERVAL explorer (scripts/explore.py): every case of the results, with its query and why failed runs failed; SVG
// drawn without libraries, data in explore-data.js (window.SERVAL_DATA), queries loaded on demand (queries/<federation>-<form>.js).
(function () {
  "use strict";
  // the data: explore-data.js (window.SERVAL_DATA), or inline JSON (#serval-data) in pages written before 2026-11-17
  var D = window.SERVAL_DATA || JSON.parse(document.getElementById("serval-data").textContent);
  var root = document.getElementById("explore");
  var ENG = D.engines, FEDS = D.federations;
  var INK = "#0b0b0b", MUTED = "#52514e", GRID = "#dedcd6", SVGNS = "http://www.w3.org/2000/svg";
  var OUTCOME = {c: "correct", w: "wrong answers", e: "error", t: "timeout"};
  var LETTER = {w: "W", e: "E", t: "T"};
  var TINT = {w: "#f4caca", e: "#fbe0d4", t: "#fbefc6"};  // the light tints of the outcomes (charts are on a light surface)
  var TEXTS = D.texts || [];
  function why(r) {  // what went wrong in a failed run: the message of the engine, and how its answers differ
    var msg = r[10] >= 0 ? TEXTS[r[10]] : "", detail = r[11] >= 0 ? TEXTS[r[11]] : "";
    if (r[4] === "w") { return detail + (msg ? ". The engine logged: " + msg : ""); }
    if (r[4] === "t") { return "stopped by the timeout (120 s)" + (msg ? ". Last error logged: " + msg : ""); }
    return msg || "no message (exit code " + r[12] + ")";
  }
  var FORM_ORDER = ["svc", "pure", "jou", "uoj"];
  // The Formulation switch (2026-12-04): one iri for both federations, i.e. LargeRDFBench's queries as written (svc) and
  // FedShop200's iri queries (pure), then var-jou and var-uoj. A case keeps its own form (its queries, its dialog).
  var SWITCH = {svc: "iri", pure: "iri", jou: "jou", uoj: "uoj"};
  var SWITCH_ORDER = ["iri", "jou", "uoj"];
  var SWITCH_LABELS = {iri: "iri", jou: "var-jou", uoj: "var-uoj"};
  var SWITCH_TITLES = {iri: "Constant SERVICE IRIs. LargeRDFBench: the queries as written by its authors",
                       jou: "A variable endpoint bound by VALUES, join over union",
                       uoj: "A variable endpoint bound by VALUES, union over join"};

  function fmtTime(v) { return (v < 1 ? v.toFixed(2) : v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString("en")) + " s"; }
  function fmtCount(v) { return Math.round(v).toLocaleString("en"); }
  function fmtBytes(v) {
    var units = [["GB", 1e9], ["MB", 1e6], ["kB", 1e3]];
    for (var i = 0; i < units.length; i++) {
      if (v >= units[i][1]) { var x = v / units[i][1]; return (x < 10 ? x.toFixed(1) : Math.round(x)) + " " + units[i][0]; }
    }
    return Math.round(v) + " B";
  }
  function tickTime(v) { return Number(v.toPrecision(1)) + " s"; }
  function tickCount(v) { return v >= 1000 ? v / 1000 + "k" : String(v); }
  function tickBytes(v) { return fmtBytes(v).replace(".0", ""); }
  var METRICS = {
    time: {label: "Execution time", lower: "execution time", col: 5, floor: 0.01, fmt: fmtTime, tick: tickTime, axis: "execution time per query"},
    wall: {label: "Process time", lower: "process time", col: 6, floor: 0.01, fmt: fmtTime, tick: tickTime,
           axis: "process time per query (start-up and exit included)"},
    calls: {label: "HTTP calls", lower: "HTTP calls", col: 7, floor: 1, fmt: fmtCount, tick: tickCount, axis: "HTTP calls per query"},
    data: {label: "Data received", lower: "data received", col: 8, floor: 100, fmt: fmtBytes, tick: tickBytes, axis: "data received per query"}
  };

  function index(id) {  // fedx-modified: the key of FeDivers-exec in the results, in addresses written before 2026-12-06
    if (id === "fedx-modified") { id = "fedivers-exec"; }
    for (var i = 0; i < ENG.length; i++) { if (ENG[i].id === id) { return i; } } return 0;
  }
  var formsOf = FEDS.map(function () { return []; });
  D.rows.forEach(function (r) { if (formsOf[r[0]].indexOf(r[1]) < 0) { formsOf[r[0]].push(r[1]); } });
  formsOf.forEach(function (f) { f.sort(function (a, b) { return FORM_ORDER.indexOf(a) - FORM_ORDER.indexOf(b); }); });

  // State, kept in the address so that a view can be shared
  var S = {fed: 0, form: "iri", metric: "time", on: ENG.map(function () { return true; }), a: index("fedx"),
           b: index("jena"), sort: "query", filter: "", view: "table", group: "template", q: ""};
  var FED_KEYS = ["lrb", "fs"];
  var opened = "";  // the address of the query in the dialog, if any (fed=..&form=..&q=..): closing it restores the view's
  function readHash() {
    location.hash.replace(/^#/, "").split("&").forEach(function (kv) {
      var p = kv.split("="), k = p[0], v = decodeURIComponent(p[1] || "");
      if (k === "fed" && (FED_KEYS.indexOf(v) >= 0 || v === "all")) { S.fed = FED_KEYS.indexOf(v); }
      if (k === "form" && (SWITCH[v] || v === "iri" || v === "all")) { S.form = SWITCH[v] || v; }  // svc, pure: iri
      if (k === "metric" && METRICS[v]) { S.metric = v; }
      if (k === "off") { v.split(",").forEach(function (id) { var i = index(id); if (ENG[i].id === id) { S.on[i] = false; } }); }
      if (k === "a" && v) { S.a = index(v); }
      if (k === "b" && v) { S.b = index(v); }
      if (k === "view" && (v === "table" || v === "bars")) { S.view = v; }
      if (k === "group" && (v === "template" || v === "instance")) { S.group = v; }
      if (k === "q") { S.q = v; }  // a query to open, in the federation and the formulation of the address
    });
    if (S.form !== "all" && formsAt(S.fed).indexOf(S.form) < 0) { S.form = formsAt(S.fed)[0]; }
  }
  function writeHash() {
    var off = ENG.filter(function (e, i) { return !S.on[i]; }).map(function (e) { return e.id; });
    var h = "fed=" + (S.fed < 0 ? "all" : FED_KEYS[S.fed]) + "&form=" + S.form + "&metric=" + S.metric + (off.length ? "&off=" + off.join(",") : "") +
            "&a=" + ENG[S.a].id + "&b=" + ENG[S.b].id + (S.view !== "table" ? "&view=" + S.view : "") +
            (S.group !== "template" ? "&group=" + S.group : "");
    if (history.replaceState) { history.replaceState(null, "", "#" + h); }
  }

  // The cases shown: those of a federation (or all, S.fed -1) and a formulation (or all, S.form "all"). A case is
  // named by its query, followed, under "All", by its federation (LRB, FS) and its formulation: e.g. q05a · FS · var-jou
  var FED_SHORT = FED_KEYS.map(function (k) { return k.toUpperCase(); });
  function formsAt(fed) {  // the values of the Formulation switch that a federation (or all, -1) has
    var forms = fed < 0 ? formsOf : [formsOf[fed]];
    return SWITCH_ORDER.filter(function (s) { return forms.some(function (x) { return x.some(function (f) { return SWITCH[f] === s; }); }); });
  }
  function scope() {
    return (S.form === "all" ? "all formulations" : SWITCH_LABELS[S.form]) + ", " + (S.fed < 0 ? "all federations" : FEDS[S.fed]);
  }
  function selection() {
    var groups = {}, by = {}, meta = {};
    D.rows.forEach(function (r) {
      if ((S.fed < 0 || r[0] === S.fed) && (S.form === "all" || SWITCH[r[1]] === S.form)) {
        var suffix = (S.fed < 0 ? " \u00b7 " + FED_SHORT[r[0]] : "") + (S.form === "all" ? " \u00b7 " + SWITCH_LABELS[SWITCH[r[1]]] : "");
        var id = r[2] + suffix, g = r[0] + " " + r[1];
        if (!by[id]) { by[id] = []; meta[id] = {fed: r[0], form: r[1], q: r[2], suffix: suffix}; (groups[g] = groups[g] || []).push(id); }
        by[id][r[3]] = r;
      }
    });
    var qs = [];
    FEDS.forEach(function (f, fed) { FORM_ORDER.forEach(function (form) { qs = qs.concat(groups[fed + " " + form] || []); }); });
    return {qs: qs, by: by, meta: meta};
  }
  function ok(r) { return r && r[4] === "c"; }
  function val(r) { var m = METRICS[S.metric]; return Math.max(r[m.col], m.floor); }
  // The repetitions of a case (federations run more than once): [outcome, time, process, calls, bytes] per run
  var RUN_COL = {time: 1, wall: 2, calls: 3, data: 4};
  var REPS = FEDS.map(function () { return 1; });
  D.rows.forEach(function (r) { if (r[14]) { REPS[r[0]] = Math.max(REPS[r[0]], r[14].length); } });
  function repsShown() { return S.fed < 0 ? Math.max.apply(null, REPS) : REPS[S.fed]; }
  function runsOf(r) { return r && r[14] ? r[14] : null; }
  function runValue(x) { return Math.max(x[RUN_COL[S.metric]], METRICS[S.metric].floor); }
  function runRange(r) {  // the smallest and largest measure of the correct runs of a case, or null
    var xs = runsOf(r);
    if (!xs) { return null; }
    var vs = xs.filter(function (x) { return x[0] === "c"; }).map(runValue);
    return vs.length > 1 ? [Math.min.apply(null, vs), Math.max.apply(null, vs)] : null;
  }
  function runsText(r) {
    var xs = runsOf(r), m = METRICS[S.metric];
    return xs ? xs.map(function (x) { return x[0] === "c" ? m.fmt(runValue(x)) : LETTER[x[0]]; }).join(" \u00b7 ") : "";
  }
  function median(xs) {
    if (!xs.length) { return null; }
    var s = xs.slice().sort(function (a, b) { return a - b; }), h = s.length >> 1;
    return s.length % 2 ? s[h] : (s[h - 1] + s[h]) / 2;
  }

  // DOM helpers
  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { if (k === "text") { n.textContent = attrs[k]; } else { n.setAttribute(k, attrs[k]); } });
    (kids || []).forEach(function (c) { n.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return n;
  }
  function sv(tag, attrs) {
    var n = document.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function swatch(e, width) {
    var s = sv("svg", {width: width || 22, height: 10, "aria-hidden": "true"});
    s.appendChild(sv("line", {x1: 1, y1: 5, x2: (width || 22) - 1, y2: 5, stroke: e.color, "stroke-width": 2.5,
                              "stroke-dasharray": e.dash || "none", "stroke-linecap": "round"}));
    return s;
  }
  function logScale(lo, hi, a, b) {
    var l0 = Math.log(lo), l1 = Math.log(hi);
    return function (v) { return a + (Math.log(v) - l0) / (l1 - l0) * (b - a); };
  }
  function decades(lo, hi) {
    var out = [];
    for (var k = Math.ceil(Math.log10(lo) - 1e-9); Math.pow(10, k) <= hi * (1 + 1e-9); k++) { out.push(Number(Math.pow(10, k).toPrecision(1))); }
    return out;
  }
  function niceStep(n) { var steps = [1, 2, 5, 10, 20, 25, 50, 100]; for (var i = 0; i < steps.length; i++) { if (n / steps[i] <= 8) { return steps[i]; } } return 100; }
  function text(x, y, s, attrs) { var t = sv("text", Object.assign({x: x, y: y, fill: MUTED, "font-size": 12}, attrs || {})); t.textContent = s; return t; }

  // Tooltip shared by the charts
  function tooltip(box) {
    var tip = el("div", {"class": "tip", role: "status"}); tip.hidden = true; box.appendChild(tip);
    return {
      show: function (html, px, py) {
        tip.innerHTML = html; tip.hidden = false;
        var w = box.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
        var left = px + 14 + tw > w ? px - tw - 14 : px + 14;
        tip.style.left = Math.max(0, left) + "px"; tip.style.top = Math.max(0, py - th - 10) + "px";
      },
      hide: function () { tip.hidden = true; }
    };
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]; }); }

  // Controls: one row above the views
  readHash();
  // a formulation that the federation does not have
  if (S.form !== "all" && formsAt(S.fed).indexOf(S.form) < 0) { S.form = formsAt(S.fed)[0]; }
  var controls = el("div", {"class": "controls"});
  function seg(name, options, get, set) {
    var fs = el("fieldset", {}, [el("legend", {text: name})]);
    var box = el("div", {"class": "seg"});
    var buttons = options.map(function (o) {
      var b = el("button", o[2] ? {type: "button", text: o[1], title: o[2]} : {type: "button", text: o[1]});
      b.addEventListener("click", function () { set(o[0]); render(); });
      box.appendChild(b);
      return {value: o[0], button: b};
    });
    fs.appendChild(box);
    return {node: fs, update: function () {
      buttons.forEach(function (x) {
        x.button.setAttribute("aria-pressed", String(x.value === get()));
        x.button.disabled = name === "Formulation" && x.value !== "all" && formsAt(S.fed).indexOf(x.value) < 0;
      });
    }};
  }
  var segs = [
    seg("Federation", FEDS.map(function (f, i) { return [i, f]; }).concat([[-1, "All"]]), function () { return S.fed; },
        function (v) { S.fed = v; if (S.form !== "all" && formsAt(v).indexOf(S.form) < 0) { S.form = formsAt(v)[0]; } }),
    seg("Formulation", SWITCH_ORDER.map(function (s) { return [s, SWITCH_LABELS[s], SWITCH_TITLES[s]]; }).concat([["all", "All"]]),
        function () { return S.form; },
        function (v) { S.form = v; }),
    seg("Measure", Object.keys(METRICS).map(function (k) { return [k, METRICS[k].label]; }), function () { return S.metric; },
        function (v) { S.metric = v; })
  ];
  segs.forEach(function (s) { controls.appendChild(s.node); });
  var chipsBox = el("div", {"class": "chips"});
  var chips = ENG.map(function (e, i) {
    var c = el("button", {type: "button", "class": "chip"}, [swatch(e), e.label]);
    c.addEventListener("click", function () { S.on[i] = !S.on[i]; render(); });
    chipsBox.appendChild(c);
    return c;
  });
  var all = el("button", {type: "button", "class": "chip"}, ["all"]);
  all.addEventListener("click", function () { var any = S.on.some(function (x) { return !x; }); S.on = S.on.map(function () { return any; }); render(); });
  chipsBox.appendChild(all);
  controls.appendChild(el("fieldset", {"class": "engines"}, [el("legend", {text: "Engines (click to show or hide)"}), chipsBox]));
  root.appendChild(controls);

  // View 1: cactus plot and summary
  root.appendChild(el("h2", {id: "cactus", text: "Queries answered correctly within a given measure"}));
  var cactusNote = el("p", {"class": "legend"});
  root.appendChild(cactusNote);
  var cactusBox = el("div", {"class": "chart"});
  root.appendChild(cactusBox);
  var summaryBox = el("div", {"class": "table-wrap"});
  root.appendChild(summaryBox);

  // View 2: two engines, case by case
  root.appendChild(el("h2", {id: "pair", text: "Two engines, query by query"}));
  var pairControls = el("p", {"class": "filter"});
  function engineSelect(label, get, set) {
    var sel = el("select", {"aria-label": label});
    ENG.forEach(function (e, i) { sel.appendChild(el("option", {value: i, text: e.label})); });
    sel.addEventListener("change", function () { set(Number(sel.value)); render(); });
    return {node: sel, update: function () { sel.value = String(get()); }};
  }
  var selA = engineSelect("Engine on the horizontal axis", function () { return S.a; }, function (v) { S.a = v; });
  var selB = engineSelect("Engine on the vertical axis", function () { return S.b; }, function (v) { S.b = v; });
  pairControls.appendChild(el("label", {}, ["Horizontal: ", selA.node])); pairControls.appendChild(document.createTextNode(" "));
  pairControls.appendChild(el("label", {}, ["vertical: ", selB.node]));
  root.appendChild(pairControls);
  // how to read it, and its legend, above the chart
  var pairNote = el("p", {"class": "legend"});
  root.appendChild(pairNote);
  var pairLegend = el("div", {"class": "bar-legend"});
  root.appendChild(pairLegend);
  var pairBox = el("div", {"class": "chart pair"});
  root.appendChild(pairBox);

  // View 3: every case, as a table or as bars; FedShop200 per template (median of its instances) or per instance
  root.appendChild(el("h2", {id: "cases", text: "Every query"}));
  var caseControls = el("div", {"class": "controls"});
  var viewSeg = seg("View", [["table", "Table"], ["bars", "Bars"]], function () { return S.view; }, function (v) { S.view = v; });
  var groupSeg = seg("Queries", [["template", "per template"], ["instance", "per instance"]], function () { return S.group; },
                     function (v) { S.group = v; });
  segs.push(viewSeg, groupSeg);
  caseControls.appendChild(viewSeg.node); caseControls.appendChild(groupSeg.node);
  var filter = el("input", {type: "search", placeholder: "e.g. q05 or C3", autocomplete: "off", "aria-label": "Filter the queries by name"});
  filter.addEventListener("input", function () { S.filter = filter.value.trim().toLowerCase(); renderCases(selection()); });
  var sort = el("select", {"aria-label": "Order of the queries"});
  [["query", "query order"], ["best", "best value first"], ["spread", "largest spread first"]].forEach(function (o) { sort.appendChild(el("option", {value: o[0], text: o[1]})); });
  sort.addEventListener("change", function () { S.sort = sort.value; renderCases(selection()); });
  caseControls.appendChild(el("fieldset", {}, [el("legend", {text: "Filter by query"}), filter]));
  caseControls.appendChild(el("fieldset", {}, [el("legend", {text: "Order"}), sort]));
  root.appendChild(caseControls);
  var casesLegend = el("p", {"class": "legend"});
  root.appendChild(casesLegend);
  var casesBox = el("div", {"class": "table-wrap"});
  root.appendChild(casesBox);
  var barsLegend = el("div", {"class": "bar-legend", "aria-label": "Legend of the bars"});
  root.appendChild(barsLegend);
  var barsBox = el("div", {"class": "chart bars"});
  root.appendChild(barsBox);

  // Details of a case: every engine, why the failed ones failed, and the query (loaded on demand)
  var dialog = el("dialog", {"class": "case", "aria-labelledby": "case-title"});
  document.body.appendChild(dialog);
  dialog.addEventListener("click", function (ev) { if (ev.target === dialog) { dialog.close(); } });
  dialog.addEventListener("close", function () { if (opened) { opened = ""; writeHash(); } });
  function loadQueries(fed, form, done) {
    var key = D.keys[fed] + "/" + form;
    window.SERVAL_QUERIES = window.SERVAL_QUERIES || {};
    if (window.SERVAL_QUERIES[key]) { done(window.SERVAL_QUERIES[key]); return; }
    if (!D.queries) { done(null); return; }
    var tag = document.createElement("script");
    tag.src = "queries/" + D.keys[fed] + "-" + form + ".js";
    tag.onload = function () { done(window.SERVAL_QUERIES[key] || {}); };
    tag.onerror = function () { done(null); };
    document.head.appendChild(tag);
  }
  // The reference answers of a query (reference/<federation>/<query>.js, scripts/explore.py write_references): its
  // GRAPH query, its variables, and its first answers
  function loadReference(fed, q, done) {
    var key = D.keys[fed] + "/" + q;
    window.SERVAL_REFERENCE = window.SERVAL_REFERENCE || {};
    if (window.SERVAL_REFERENCE[key]) { done(window.SERVAL_REFERENCE[key]); return; }
    var tag = document.createElement("script");
    tag.src = "reference/" + D.keys[fed] + "/" + q + ".js";
    tag.onload = function () { done(window.SERVAL_REFERENCE[key] || null); };
    tag.onerror = function () { done(null); };
    document.head.appendChild(tag);
  }
  function fillReference(box, r, counts) {
    box.innerHTML = "";
    if (!r) {
      box.appendChild(el("p", {"class": "legend", text: "(the reference answers are not available on this copy of the site)"}));
      return;
    }
    box.appendChild(el("p", {"class": "legend", text: "The reference answers of a query are those of its iri query with " +
      "every SERVICE clause evaluated as a GRAPH clause on its member, computed with all the data by the backend of the " +
      "federation (scripts/ground_truth.py); they are the same for every formulation of the query." +
      (r.rewritten ? " This GRAPH query is rewritten so that the backend answers it in time, with the same answers " +
       "(" + r.rewritten + ": its comments say why)." : "")}));
    var copyRef = el("button", {type: "button", "class": "chip", text: "copy"});
    copyRef.addEventListener("click", function () {
      if (navigator.clipboard) { navigator.clipboard.writeText(r.query).then(function () { copyRef.textContent = "copied"; }); }
    });
    var code = el("code");
    if (window.SERVAL_SPARQL) { code.innerHTML = window.SERVAL_SPARQL.highlight(r.query); } else { code.textContent = r.query; }
    box.appendChild(el("div", {"class": "case-head"}, [el("h4", {text: "The GRAPH query"}), el("span", {"class": "buttons"}, [copyRef])]));
    box.appendChild(el("pre", {"class": "query formatted"}, [code]));
    var total = counts ? counts[0] : r.rows.length, shown = r.rows.length;
    box.appendChild(el("h4", {text: shown < total ? "Its first " + fmtCount(shown) + " answers, of " + fmtCount(total) :
      "Its " + fmtCount(total) + (total === 1 ? " answer" : " answers")}));
    if (shown) {
      var head = el("tr", {}, [el("th", {scope: "col", "class": "r", text: "#"})].concat(r.vars.map(function (v) {
        return el("th", {scope: "col", "class": "l", text: "?" + v}); })));
      var tb = el("tbody");
      r.rows.forEach(function (row, i) {
        tb.appendChild(el("tr", {}, [el("td", {"class": "r", text: String(i + 1)})].concat(row.map(function (t) {
          return el("td", {"class": "l", text: t === null ? "" : t}); }))));
      });
      box.appendChild(el("div", {"class": "table-wrap answers"}, [el("table", {}, [el("thead", {}, [head]), tb])]));
    }
    var notes = "In the order in which the backend returned them, which is not compared; an empty cell is an unbound " +
      "variable; literals and IRIs as in SPARQL. Engines are judged against all the answers, as a multiset.";
    if (counts && counts[1] >= 0) {
      notes += " The query ends with a LIMIT: without it, the query has " + fmtCount(counts[1]) + " answers, and the answers " +
        "of an engine are correct if they are included in those (as a multiset), number at most the LIMIT, and either " +
        "fill it or are all the answers (ties in ORDER BY make the exact prefix engine-dependent).";
    }
    box.appendChild(el("p", {"class": "legend", text: notes}));
    if (r.archive) {
      var link = el("a", {href: (D.repository || "") + "/blob/main/" + r.archive, text: r.archive});
      box.appendChild(el("p", {"class": "legend"}, ["All the answers: ", link, ", file " + r.file +
        " (tar -xJf " + r.archive + " " + r.file + ")."]));
    }
  }
  function showDialog() {
    dialog.scrollTop = 0;
    if (dialog.open) { return; }
    if (dialog.showModal) { dialog.showModal(); } else { dialog.setAttribute("open", ""); }
  }
  function dialogHead(title) {
    dialog.innerHTML = "";
    var close = el("button", {type: "button", "class": "close", "aria-label": "Close", text: "\u00d7"});
    close.addEventListener("click", function () { dialog.close(); });
    dialog.appendChild(el("div", {"class": "case-head"}, [el("h2", {id: "case-title"}, title), close]));
  }
  // The cases of an engine with a given outcome (a W, E or T count of the summary table): each opens its case
  function openList(i, o) {
    var sel = selection(), qs = sel.qs.filter(function (q) { var r = sel.by[q][i]; return r && r[4] === o; });
    dialogHead([swatch(ENG[i], 16), " " + ENG[i].label + ": " + OUTCOME[o] + " \u2014 " + scope()]);
    dialog.appendChild(el("p", {"class": "legend", text: qs.length + " of the " + sel.qs.length + " queries. Click a query for " +
      "every engine's outcome, the query, and the command that replays it."}));
    var tb = el("tbody");
    qs.forEach(function (q) {
      var r = sel.by[q][i];
      var open = el("button", {type: "button", "class": "linkish", text: q, title: "Details and query of " + q});
      open.addEventListener("click", function () {
        openCase(q, i, {text: "\u2190 " + (qs.length > 1 ? "the " + qs.length + " queries" : "the query") + " of " + ENG[i].label + " with " +
                        {w: "wrong answers", e: "an error", t: "a timeout"}[o], fn: function () { openList(i, o); }});
      });
      tb.appendChild(el("tr", {}, [el("th", {scope: "row", "class": "l"}, [open]),
        el("td", {"class": "r", text: r[13] >= 0 ? fmtCount(r[13]) : "\u2013"}),
        el("td", {"class": "r", text: fmtTime(r[5])}),
        el("td", {"class": "l why", text: why(r)})]));
    });
    var head = el("tr", {}, ["Query", "answers", "execution", "why it failed"].map(function (h, j) {
      return el("th", {scope: "col", "class": j === 0 || j === 3 ? "l" : "r", text: h}); }));
    dialog.appendChild(el("div", {"class": "table-wrap"}, [el("table", {}, [el("thead", {}, [head]), tb])]));
    dialog.appendChild(el("p", {"class": "legend", text: "Median run of the repetitions, if any; the time of a failed run " +
      "is that until it failed."}));
    showDialog();
  }
  function caseRows(fed, form, q) {  // the runs of a query in a form, by engine, whatever the selection
    var rows = [];
    D.rows.forEach(function (r) { if (r[0] === fed && r[1] === form && r[2] === q) { rows[r[3]] = r; } });
    return rows;
  }
  // A case: its id in the selection, or {fed, form, q} for a query outside it (another formulation, an address)
  function openCase(id, picked, back) {
    var c = typeof id === "string" ? selection().meta[id] : id;
    if (!c) { return; }
    var q = c.q, fed = c.fed, form = c.form, rows = caseRows(fed, form, q);
    if (!rows.length) { return; }
    dialogHead([q + " \u2014 " + D.forms[form] + ", " + FEDS[fed]]);
    // the formulations of the query: the dialog moves from one to another
    var others = formsOf[fed].filter(function (f) { return caseRows(fed, f, q).length; });
    if (others.length > 1) {
      dialog.appendChild(el("div", {"class": "case-forms"}, [el("span", {"class": "legend", text: "Formulation"}),
        el("div", {"class": "seg", role: "group", "aria-label": "Formulation of the query"}, others.map(function (f) {
          var b = el("button", {type: "button", "aria-pressed": String(f === form), title: SWITCH_TITLES[SWITCH[f]],
                                text: SWITCH_LABELS[SWITCH[f]]});
          b.addEventListener("click", function () { if (f !== form) { openCase({fed: fed, form: f, q: q}, picked, back); } });
          return b;
        }))]));
    }
    opened = "fed=" + FED_KEYS[fed] + "&form=" + SWITCH[form] + "&q=" + encodeURIComponent(q);
    if (history.replaceState) { history.replaceState(null, "", "#" + opened); }
    if (back) {
      var ret = el("button", {type: "button", "class": "linkish", text: back.text});
      ret.addEventListener("click", back.fn);
      dialog.insertBefore(el("p", {"class": "back"}, [ret]), dialog.firstChild);
    }
    var ref = D.reference && D.reference[fed] ? D.reference[fed][q + "-" + form] : null;
    if (ref) {
      dialog.appendChild(el("p", {text: "Reference answers: " + fmtCount(ref[0]) + " rows" +
        (ref[1] >= 0 ? " (" + fmtCount(ref[1]) + " without its LIMIT)" : "") + "."}));
    }
    var withRuns = rows.some(function (r) { return runsOf(r); });
    var heads = ["Engine", "outcome", "answers"].concat(withRuns ? ["the " + REPS[fed] + " runs: " + METRICS[S.metric].lower] : [])
      .concat(["execution", "process", "calls", "data", "why it failed"]);
    var head = el("tr", {}, heads.map(function (h, j) {
      return el("th", {scope: "col", "class": j === 0 || h === "why it failed" ? "l" : "r", text: h}); }));
    var tb = el("tbody");
    ENG.forEach(function (e, i) {
      var r = rows[i];
      if (!r) { return; }
      var good = ok(r);
      tb.appendChild(el("tr", {"class": i === picked ? "picked" : ""}, [
        el("th", {scope: "row", "class": "l"}, [swatch(e, 16), " " + e.label]),
        el("td", {"class": "r" + (good ? "" : " o-" + r[4]), text: OUTCOME[r[4]]}),
        el("td", {"class": "r", text: r[13] >= 0 ? fmtCount(r[13]) : "\u2013"})].concat(withRuns ? [
        el("td", {"class": "r", text: runsText(r)})] : []).concat([
        el("td", {"class": "r", text: fmtTime(r[5])}), el("td", {"class": "r", text: fmtTime(r[6])}),
        el("td", {"class": "r", text: fmtCount(r[7])}), el("td", {"class": "r", text: fmtBytes(r[8])}),
        el("td", {"class": "l why", text: good ? "" : why(r)})])));
    });
    dialog.appendChild(el("div", {"class": "table-wrap"}, [el("table", {}, [el("thead", {}, [head]), tb])]));
    var reps = 0;
    rows.forEach(function (r) { if (r) { reps = Math.max(reps, r[9].split(" ").length); } });
    dialog.appendChild(el("p", {"class": "legend", text: (reps > 1 ? "Median run of " + reps + " repetitions" : "One run") +
      "; the times and calls of a failed run are those until it failed."}));
    // the query: formatted for reading (white space only, scripts/sparql-format.js) or exactly as received
    var copy = el("button", {type: "button", "class": "chip", text: "copy as received"});
    var toggle = el("button", {type: "button", "class": "chip", text: "as received"});
    var pre = el("pre", {"class": "query formatted"}, [el("code", {text: "loading the query\u2026"})]);
    var original = null, formatted = true;
    dialog.appendChild(el("div", {"class": "case-head"}, [el("h3", {text: "The query the engines received"}),
      el("span", {"class": "buttons"}, [toggle, copy])]));
    dialog.appendChild(el("p", {"class": "legend", text: "Formatted for reading: only the white space differs from the text the engines received (\u201cas received\u201d). Members are addressed through the endpoint proxy; Comunica received the same query with the members addressed by path (its HTTP client drops the query string of endpoint IRIs)."}));
    dialog.appendChild(pre);
    function showQuery() {
      if (original === null) { return; }
      var code = pre.firstChild;
      if (formatted && window.SERVAL_SPARQL) {
        code.innerHTML = window.SERVAL_SPARQL.highlight(original); pre.className = "query formatted"; toggle.textContent = "as received";
      } else {
        code.textContent = original; pre.className = "query"; toggle.textContent = "formatted";
      }
    }
    toggle.addEventListener("click", function () { formatted = !formatted; showQuery(); });
    copy.addEventListener("click", function () {
      if (navigator.clipboard && original !== null) { navigator.clipboard.writeText(original).then(function () { copy.textContent = "copied"; }); }
    });
    loadQueries(fed, form, function (qs) {
      if (qs === null || !qs[q]) {
        pre.firstChild.textContent = qs === null ? "(the queries are not available on this copy of the site)" : "(query not found)";
        return;
      }
      original = qs[q];
      showQuery();
    });
    // the reference answers: the GRAPH query whose answers they are and its first answers, loaded when opened
    if (D.references && D.references[fed] && D.references[fed].indexOf(q) >= 0) {
      var refBox = el("details", {"class": "reference"});
      var refBody = el("div", {}, [el("p", {"class": "legend", text: "loading the reference answers\u2026"})]);
      refBox.appendChild(el("summary", {}, [el("h3", {text: "The reference answers and their GRAPH query"})]));
      refBox.appendChild(refBody);
      var refLoaded = false;
      refBox.addEventListener("toggle", function () {
        if (refBox.open && !refLoaded) { refLoaded = true; loadReference(fed, q, function (r) { fillReference(refBody, r, ref); }); }
      });
      dialog.appendChild(refBox);
    }
    // the command that replays the case in a copy of the benchmark (scripts/rerun.py): the engine picked, or every
    // engine of the table
    var ids = ENG.filter(function (e, i) { return rows[i]; }).map(function (e) { return e.id; });
    var pickE = el("select", {"aria-label": "Engines to replay"}, [el("option", {value: "", text: "every engine"})].concat(
      ENG.map(function (e, i) { return rows[i] ? el("option", {value: e.id, text: e.label}) : null; })
        .filter(function (x) { return x; })));
    if (typeof picked === "number" && rows[picked]) { pickE.value = ENG[picked].id; }
    var cmd = el("code"), copyCmd = el("button", {type: "button", "class": "chip", text: "copy"});
    function setCmd() {
      cmd.textContent = "python3 scripts/rerun.py " + D.keys[fed] + " " + form + " " + q + " " + (pickE.value || ids.join(" "));
      copyCmd.textContent = "copy";
    }
    setCmd();
    pickE.addEventListener("change", setCmd);
    copyCmd.addEventListener("click", function () {
      if (navigator.clipboard) { navigator.clipboard.writeText(cmd.textContent).then(function () { copyCmd.textContent = "copied"; }); }
    });
    dialog.appendChild(el("div", {"class": "case-head"}, [el("h3", {text: "Replay this query"}),
      el("span", {"class": "buttons"}, [pickE, copyCmd])]));
    dialog.appendChild(el("pre", {"class": "cmd"}, [cmd]));
    dialog.appendChild(el("p", {"class": "legend", text: "In a copy of the benchmark, with the endpoint of the federation " +
      "started (python3 scripts/endpoint.py start " + D.keys[fed] + "), this command runs the query again as the " +
      "campaign ran it and prints the runs next to the recorded ones. It writes nothing to the results: the runs go to " +
      "a temporary directory, through a second endpoint proxy whose log stays there."}));
    showDialog();
  }

  function render() {
    writeHash();
    segs.forEach(function (s) { s.update(); });
    chips.forEach(function (c, i) { c.setAttribute("aria-pressed", String(S.on[i])); });
    selA.update(); selB.update();
    var sel = selection();
    renderCactus(sel); renderPair(sel); renderCases(sel);
  }

  function renderCactus(sel) {
    // drawn at the width of its box, so that its text keeps its size on a phone
    var m = METRICS[S.metric], n = sel.qs.length, W = Math.max(340, Math.min(900, cactusBox.clientWidth - 16 || 900));
    var H = W < 600 ? 340 : 430, M = {l: 66, r: 18, t: 12, b: 46};
    var curves = [], best = {};
    ENG.forEach(function (e, i) {
      if (!S.on[i]) { return; }
      var pts = [];
      sel.qs.forEach(function (q) {
        var r = sel.by[q][i];
        if (ok(r)) { pts.push([val(r), q]); if (!(q in best) || val(r) < best[q][0]) { best[q] = [val(r), q, i]; } }
      });
      pts.sort(function (a, b) { return a[0] - b[0]; });
      curves.push({e: e, i: i, pts: pts});
    });
    var bestPts = Object.keys(best).map(function (q) { return best[q]; }).sort(function (a, b) { return a[0] - b[0]; });
    var hi = m.floor * 10;
    curves.forEach(function (c) { c.pts.forEach(function (p) { hi = Math.max(hi, p[0]); }); });
    hi *= 1.3;
    var x = function (k) { return M.l + k / Math.max(n, 1) * (W - M.l - M.r); };
    var y = logScale(m.floor, hi, H - M.b, M.t);
    var svg = sv("svg", {viewBox: "0 0 " + W + " " + H, role: "img",
                         "aria-label": "Cactus plot: " + m.label + " of the queries each engine answered correctly, " + scope()});
    decades(m.floor, hi).forEach(function (v) {
      svg.appendChild(sv("line", {x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), stroke: GRID, "stroke-width": 1}));
      svg.appendChild(text(M.l - 8, y(v) + 4, m.tick(v), {"text-anchor": "end"}));
    });
    var step = niceStep(n);
    for (var k = 0; k <= n; k += step) { svg.appendChild(text(x(k), H - M.b + 18, String(k), {"text-anchor": "middle"})); }
    svg.appendChild(sv("line", {x1: M.l, x2: W - M.r, y1: H - M.b, y2: H - M.b, stroke: MUTED, "stroke-width": 1}));
    svg.appendChild(text((M.l + W - M.r) / 2, H - 8, "queries answered correctly (of " + n + ")", {"text-anchor": "middle", fill: INK}));
    svg.appendChild(text(14, (M.t + H - M.b) / 2, m.axis, {"text-anchor": "middle", fill: INK,
                                                            transform: "rotate(-90 14 " + (M.t + H - M.b) / 2 + ")"}));
    function path(pts) { return pts.map(function (p, j) { return (j ? "L" : "M") + x(j + 1).toFixed(1) + " " + y(p[0]).toFixed(1); }).join(""); }
    curves.forEach(function (c) {
      if (!c.pts.length) { return; }
      svg.appendChild(sv("path", {d: path(c.pts), fill: "none", stroke: c.e.color, "stroke-width": 2, "stroke-linejoin": "round",
                                  "stroke-dasharray": c.e.dash || "none"}));
      var last = c.pts[c.pts.length - 1];
      svg.appendChild(sv("circle", {cx: x(c.pts.length), cy: y(last[0]), r: 3.5, fill: c.e.color, stroke: "#ffffff", "stroke-width": 1.5}));
    });
    if (bestPts.length) {
      svg.appendChild(sv("path", {d: path(bestPts), fill: "none", stroke: INK, "stroke-width": 2, "stroke-dasharray": "2 4",
                                  "stroke-linecap": "round"}));
    }
    var cross = sv("line", {y1: M.t, y2: H - M.b, stroke: MUTED, "stroke-width": 1, visibility: "hidden"});
    var dot = sv("circle", {r: 5, fill: INK, stroke: "#ffffff", "stroke-width": 2, visibility: "hidden"});
    svg.appendChild(cross); svg.appendChild(dot);
    var hit = sv("rect", {x: M.l, y: M.t, width: W - M.l - M.r, height: H - M.t - M.b, fill: "transparent"});
    svg.appendChild(hit);
    cactusBox.innerHTML = "";
    cactusBox.appendChild(svg);
    var tip = tooltip(cactusBox);
    var bestCurve = {e: {label: "best of the engines shown", color: INK}, pts: bestPts, best: true};
    var hover = null;
    hit.style.cursor = "pointer";
    hit.addEventListener("click", function () { if (hover) { openCase(hover.q, hover.i); } });
    hit.addEventListener("pointermove", function (ev) {
      var r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width, sy = (ev.clientY - r.top) * H / r.height;
      var k = Math.max(1, Math.min(n, Math.round((sx - M.l) / (W - M.l - M.r) * n)));
      var pick = null, dist = Infinity;
      curves.concat([bestCurve]).forEach(function (c) {
        if (c.pts.length >= k) { var d = Math.abs(y(c.pts[k - 1][0]) - sy); if (d < dist) { dist = d; pick = c; } }
      });
      if (!pick) { hover = null; tip.hide(); cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); return; }
      var p = pick.pts[k - 1];
      hover = {q: p[1], i: pick.best ? p[2] : pick.i};
      cross.setAttribute("x1", x(k)); cross.setAttribute("x2", x(k)); cross.setAttribute("visibility", "visible");
      dot.setAttribute("cx", x(k)); dot.setAttribute("cy", y(p[0])); dot.setAttribute("fill", pick.e.color); dot.setAttribute("visibility", "visible");
      tip.show("<b>" + esc(pick.e.label) + "</b><br>" + k + (k === 1 ? "st" : k === 2 ? "nd" : k === 3 ? "rd" : "th") +
               " fastest of its " + pick.pts.length + " correct answers<br>" + esc(p[1]) + (pick.best ? " (" + esc(ENG[p[2]].label) + ")" : "") +
               ": " + m.fmt(p[0]) + "<br><i>click for the query</i>", (ev.clientX - cactusBox.getBoundingClientRect().left), (ev.clientY - cactusBox.getBoundingClientRect().top));
    });
    hit.addEventListener("pointerleave", function () { tip.hide(); cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); });
    cactusNote.textContent = scope().charAt(0).toUpperCase() + scope().slice(1) + ", " + n + " queries" +
      (S.fed < 0 || S.form === "all" ? " (named query \u00b7 " + (S.fed < 0 ? "federation, LRB or FS" : "") +
       (S.fed < 0 && S.form === "all" ? " \u00b7 " : "") + (S.form === "all" ? "formulation" : "") + ")" : "") + ". Each curve sorts the " + m.lower +
      " of the queries an engine answered correctly; dotted: the best of the engines shown for each query (with every engine and the execution time: the virtual best engine). Hover a curve for its queries. In the table below, click a W (wrong answers), E (error) or T (timeout) count for its queries.";

    // summary table
    var rows = curves.map(function (c) {
      var count = {c: 0, w: 0, e: 0, t: 0}, ratios = [], total = 0, bestOn = 0;
      sel.qs.forEach(function (q) {
        var r = sel.by[q][c.i];
        if (!r) { return; }
        count[r[4]]++;
        if (ok(r)) { total += val(r); ratios.push(val(r) / best[q][0]); if (val(r) === best[q][0]) { bestOn++; } }
      });
      return {e: c.e, i: c.i, count: count, total: total, ratio: median(ratios), bestOn: bestOn};
    });
    var HEADS = {W: "wrong answers", E: "error", T: "timeout"};
    var t = el("table", {}, [el("thead", {}, [el("tr", {}, ["Engine", "correct", "W", "E", "T", m.label + " (correct answers)",
      "median × best", "best on"].map(function (h, j) {
        var th = el("th", {scope: "col", "class": j ? "r" : "l", text: h});
        if (HEADS[h]) { th.title = HEADS[h] + ": click a count for its queries"; }
        return th;
      }))])]);
    var tb = el("tbody");
    function failCount(r, o) {  // a count of failed cases: a link to their list
      var n = r.count[o];
      if (!n) { return el("td", {"class": "r", text: "0"}); }
      var b = el("button", {type: "button", "class": "linkish", text: n,
                            "aria-label": "The " + n + " queries of " + r.e.label + ": " + OUTCOME[o]});
      b.addEventListener("click", function () { openList(r.i, o); });
      return el("td", {"class": "r o-" + o}, [b]);
    }
    rows.forEach(function (r) {
      tb.appendChild(el("tr", {}, [el("th", {scope: "row", "class": "l"}, [swatch(r.e, 16), " " + r.e.label]),
        el("td", {"class": "r", text: r.count.c}), failCount(r, "w"), failCount(r, "e"), failCount(r, "t"),
        el("td", {"class": "r", text: r.count.c ? m.fmt(r.total) : "–"}),
        el("td", {"class": "r", text: r.ratio === null ? "–" : r.ratio.toFixed(1)}), el("td", {"class": "r", text: r.bestOn})]));
    });
    var bestTotal = bestPts.reduce(function (s, p) { return s + p[0]; }, 0);
    tb.appendChild(el("tr", {"class": "space"}, [el("th", {scope: "row", "class": "l", text: "best of the engines shown"}),
      el("td", {"class": "r", text: bestPts.length}), el("td"), el("td"), el("td"), el("td", {"class": "r", text: bestPts.length ? m.fmt(bestTotal) : "–"}),
      el("td", {"class": "r", text: "1.0"}), el("td")]));
    t.appendChild(tb);
    summaryBox.innerHTML = "";
    summaryBox.appendChild(t);
  }

  function renderPair(sel) {
    // one point per case answered correctly by both engines: the measure of A (horizontal) against that of B
    // (vertical); a case that only one of them answers correctly is drawn on the strip "fails" of the other
    var m = METRICS[S.metric], A = ENG[S.a], B = ENG[S.b], W = Math.max(320, Math.min(520, pairBox.clientWidth - 16 || 520));
    var H = W - 10, M = {l: 66, r: 10, t: 10, b: 54}, BAND = 18, GAP = 10;
    var better = {time: "faster", wall: "faster", calls: "fewer calls", data: "less data"}[S.metric] || "better";
    var verb = {time: "is faster", wall: "is faster", calls: "needs fewer calls", data: "receives less data"}[S.metric] || "is better";
    var pts = [], onlyA = [], onlyB = [], neither = 0, hi = m.floor * 10;
    sel.qs.forEach(function (q) {
      var ra = sel.by[q][S.a], rb = sel.by[q][S.b];
      if (ok(ra) && ok(rb)) { pts.push({a: val(ra), b: val(rb), q: q}); hi = Math.max(hi, val(ra), val(rb)); }
      else if (ok(ra)) { onlyA.push({a: val(ra), q: q, other: rb}); hi = Math.max(hi, val(ra)); }
      else if (ok(rb)) { onlyB.push({b: val(rb), q: q, other: ra}); hi = Math.max(hi, val(rb)); }
      else { neither++; }
    });
    hi *= 1.3;
    var x0 = M.l, x1 = W - M.r - BAND - GAP, y0 = H - M.b, y1 = M.t + BAND + GAP;  // the plot; the strips beyond it
    var x = logScale(m.floor, hi, x0, x1), y = logScale(m.floor, hi, y0, y1);
    var xFail = W - M.r - BAND / 2, yFail = M.t + BAND / 2, STRIP = "#efeee9";
    var colorB = B.color === A.color ? INK : B.color;
    var svg = sv("svg", {viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "Scatter plot: " + m.label + " of " + A.label + " against " + B.label});
    svg.appendChild(sv("rect", {x: x0, y: M.t, width: x1 - x0, height: BAND, fill: STRIP}));
    svg.appendChild(sv("rect", {x: W - M.r - BAND, y: y1, width: BAND, height: y0 - y1, fill: STRIP}));
    svg.appendChild(text(x0 - 8, yFail + 4, "fails", {"text-anchor": "end"}));
    svg.appendChild(text(xFail, y0 + 18, "fails", {"text-anchor": "middle"}));
    decades(m.floor, hi).forEach(function (v) {
      svg.appendChild(sv("line", {x1: x0, x2: x1, y1: y(v), y2: y(v), stroke: GRID}));
      svg.appendChild(sv("line", {y1: y1, y2: y0, x1: x(v), x2: x(v), stroke: GRID}));
      svg.appendChild(text(x0 - 8, y(v) + 4, m.tick(v), {"text-anchor": "end"}));
      svg.appendChild(text(x(v), y0 + 18, m.tick(v), {"text-anchor": "middle"}));
    });
    // the diagonal (equal measures) and the lines of a factor of 10
    svg.appendChild(sv("line", {x1: x(m.floor), y1: y(m.floor), x2: x(hi), y2: y(hi), stroke: MUTED, "stroke-dasharray": "5 4"}));
    if (hi / m.floor > 100) {
      svg.appendChild(sv("line", {x1: x(m.floor), y1: y(m.floor * 10), x2: x(hi / 10), y2: y(hi), stroke: "#a8a6a0", "stroke-dasharray": "1 4"}));
      svg.appendChild(sv("line", {x1: x(m.floor * 10), y1: y(m.floor), x2: x(hi), y2: y(hi / 10), stroke: "#a8a6a0", "stroke-dasharray": "1 4"}));
      svg.appendChild(text(x(hi / 10) - 4, y(hi) + 12, "10×", {"text-anchor": "end", "font-size": 11}));
      svg.appendChild(text(x(hi) - 2, y(hi / 10) + 14, "10×", {"text-anchor": "end", "font-size": 11}));
    }
    svg.appendChild(text((x0 + x1) / 2, H - 14, A.label + ": " + m.lower, {"text-anchor": "middle", fill: INK}));
    svg.appendChild(text(14, (y1 + y0) / 2, B.label + ": " + m.lower, {"text-anchor": "middle", fill: INK,
                                                                          transform: "rotate(-90 14 " + (y1 + y0) / 2 + ")"}));
    var aBetter = 0, bBetter = 0, equal = 0, marks = [];
    function dot(cx, cy, fill, item) {
      svg.appendChild(sv("circle", {cx: cx.toFixed(1), cy: cy.toFixed(1), r: 3.5, fill: fill, "fill-opacity": 0.85,
                                    stroke: "#ffffff", "stroke-width": 1}));
      marks.push({x: cx, y: cy, item: item});
    }
    pts.forEach(function (p) {
      if (p.a < p.b) { aBetter++; } else if (p.b < p.a) { bBetter++; } else { equal++; }
      dot(x(p.a), y(p.b), p.a < p.b ? A.color : p.b < p.a ? colorB : MUTED, p);
    });
    onlyA.forEach(function (p) { dot(x(p.a), yFail, A.color, p); });
    onlyB.forEach(function (p) { dot(xFail, y(p.b), colorB, p); });
    // the two halves, named in their corners, at the height that covers the fewest points (drawn last, with a halo)
    function place(xa, xb, ys) {
      var best = ys[0], least = Infinity;
      ys.forEach(function (yy) {
        var n = marks.filter(function (k) { return k.x > xa - 6 && k.x < xb + 6 && Math.abs(k.y - (yy - 4)) < 11; }).length;
        if (n < least) { least = n; best = yy; }
      });
      return best;
    }
    var la = A.label + " " + better, lb = B.label + " " + better, cw = 6.6;
    var ya = place(x0 + 6, x0 + 20 + la.length * cw, [16, 36, 56, 76].map(function (d) { return y1 + d; }));
    var yb = place(x1 - 20 - lb.length * cw, x1 - 6, [8, 28, 48, 68].map(function (d) { return y0 - d; }));
    var halo = {stroke: "#ffffff", "stroke-width": 3, "paint-order": "stroke", "stroke-linejoin": "round"};
    svg.appendChild(sv("circle", {cx: x0 + 12, cy: ya - 4, r: 4, fill: A.color}));
    svg.appendChild(text(x0 + 20, ya, la, Object.assign({fill: INK}, halo)));
    svg.appendChild(sv("circle", {cx: x1 - 12, cy: yb - 4, r: 4, fill: colorB}));
    svg.appendChild(text(x1 - 20, yb, lb, Object.assign({fill: INK, "text-anchor": "end"}, halo)));
    pairBox.innerHTML = "";
    pairBox.appendChild(svg);
    var tip = tooltip(pairBox);
    function factor(p) {
      if (p.a === p.b) { return "equal"; }
      var f = Math.max(p.a, p.b) / Math.min(p.a, p.b);
      return (p.a < p.b ? A.label : B.label) + ": " + (f < 10 ? f.toFixed(1) : Math.round(f)) + " times " + better;
    }
    function describe(p) {
      var head = "<b>" + esc(p.q) + "</b><br>";
      if ("a" in p && "b" in p) {
        return head + esc(A.label) + ": " + m.fmt(p.a) + "<br>" + esc(B.label) + ": " + m.fmt(p.b) + "<br>" + esc(factor(p));
      }
      var good = "a" in p ? A : B, bad = "a" in p ? B : A, v = "a" in p ? p.a : p.b;
      return head + esc(good.label) + ": " + m.fmt(v) + "<br>" + esc(bad.label) + ": " + esc(OUTCOME[p.other[4]]) +
        (why(p.other) ? " (" + esc(why(p.other).slice(0, 120)) + ")" : "");
    }
    function pick(ev) {
      var r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width, sy = (ev.clientY - r.top) * H / r.height;
      var best = null, dist = 12;
      marks.forEach(function (k) { var d = Math.hypot(k.x - sx, k.y - sy); if (d < dist) { dist = d; best = k.item; } });
      return best;
    }
    svg.addEventListener("pointermove", function (ev) {
      var p = pick(ev);
      if (!p) { tip.hide(); return; }
      var box = pairBox.getBoundingClientRect();
      tip.show(describe(p) + "<br><i>click for the query</i>", ev.clientX - box.left, ev.clientY - box.top);
    });
    svg.addEventListener("pointerleave", function () { tip.hide(); });
    svg.style.cursor = "pointer";
    svg.addEventListener("click", function (ev) { var p = pick(ev); if (p) { openCase(p.q, S.a); } });
    pairNote.textContent = "Each point is a query: its position gives the " + m.lower + " of " + A.label + " (horizontal) and of " +
      B.label + " (vertical), on logarithmic scales. Above the dashed diagonal, " + A.label + " " + verb + "; below it, " +
      B.label + " " + verb + ". The dotted lines mark a factor of 10. A query that only one engine answers correctly is on " +
      "the gray strip “fails” of the other engine. Hover a point for its values; click it for the query.";
    pairLegend.innerHTML = "";
    function key(color, label) {
      var k = sv("svg", {width: 12, height: 12, "aria-hidden": "true"});
      k.appendChild(sv("circle", {cx: 6, cy: 6, r: 4.5, fill: color}));
      return el("span", {}, [k, label]);
    }
    pairLegend.appendChild(key(A.color, A.label + " " + better + ": " + aBetter + (onlyA.length ? " + " + onlyA.length + " where " + B.label + " fails" : "")));
    pairLegend.appendChild(key(colorB, B.label + " " + better + ": " + bBetter + (onlyB.length ? " + " + onlyB.length + " where " + A.label + " fails" : "")));
    if (equal) { pairLegend.appendChild(key(MUTED, "equal: " + equal)); }
    pairLegend.appendChild(el("span", {"class": "sep", text: "both fail: " + neither}));
  }

  function template(id, sel) { var c = sel.meta[id]; return c.q.replace(/[a-j]$/, "") + c.suffix; }
  function hasInstances(sel) { return sel.qs.some(function (id) { return /\d[a-j]$/.test(sel.meta[id].q); }); }
  function failNote(f) { return ["w", "e", "t"].filter(function (o) { return f[o]; }).map(function (o) { return f[o] + LETTER[o]; }).join(" "); }
  function dominant(f) {
    var best = null;
    ["w", "e", "t"].forEach(function (o) { if (f[o] && (best === null || f[o] > f[best])) { best = o; } });
    return best;
  }
  // The rows of view 3: one per case, or per template (the median of the measure over its correct instances)
  function caseItems(sel, shown) {
    var grouped = S.group === "template" && hasInstances(sel), byKey = {}, list = [];
    sel.qs.forEach(function (q) {
      var k = grouped ? template(q, sel) : q;
      if (!byKey[k]) { byKey[k] = {label: k, cases: []}; list.push(byKey[k]); }
      byKey[k].cases.push(q);
    });
    list = list.filter(function (it) {
      return !S.filter || it.label.toLowerCase().indexOf(S.filter) >= 0 ||
        it.cases.some(function (q) { return q.toLowerCase().indexOf(S.filter) >= 0 || template(q, sel).toLowerCase() === S.filter; });
    });
    list.forEach(function (it) {
      var vs = [];
      it.cells = {};
      it.group = grouped && !(it.cases.length === 1 && it.cases[0] === it.label);  // a query without instances (LRB) stays a case
      shown.forEach(function (i) {
        var vals = [], fails = {}, n = 0, single = null;
        it.cases.forEach(function (q) {
          var r = sel.by[q][i];
          if (!r) { return; }
          n++; single = r;
          if (ok(r)) { vals.push(val(r)); } else { fails[r[4]] = (fails[r[4]] || 0) + 1; }
        });
        var c = {value: median(vals), n: n, correct: vals.length, fails: fails, row: it.cases.length === 1 ? single : null};
        it.cells[i] = c;
        if (c.value !== null) { vs.push(c.value); }
      });
      it.best = vs.length ? Math.min.apply(null, vs) : null;
      it.spread = vs.length > 1 ? Math.max.apply(null, vs) / Math.min.apply(null, vs) : 0;
    });
    if (S.sort === "best") { list.sort(function (a, b) { return (a.best === null) - (b.best === null) || a.best - b.best; }); }
    if (S.sort === "spread") { list.sort(function (a, b) { return b.spread - a.spread; }); }
    return {list: list, grouped: grouped};
  }
  function formNote() { return S.form === "all" ? "" : " (" + SWITCH_LABELS[S.form] + ")"; }  // under "All", the name has it
  function cellTitle(it, i, c, grouped) {
    var m = METRICS[S.metric];
    if (!grouped && c.row) {
      var r = c.row;
      return ENG[i].label + ", " + it.label + formNote() + ": " + OUTCOME[r[4]] +
        (r[13] >= 0 ? ", " + fmtCount(r[13]) + " answers" : "") + "; execution " + fmtTime(r[5]) + ", process " + fmtTime(r[6]) +
        ", " + fmtCount(r[7]) + " calls, " + fmtBytes(r[8]) + " received" +
        (runsOf(r) ? "; the " + runsOf(r).length + " runs (" + METRICS[S.metric].lower + "): " + runsText(r) : "") +
        (ok(r) ? "" : "\n" + why(r));
    }
    return ENG[i].label + ", " + it.label + formNote() + ": " + c.correct + " of " + c.n + " instances correct" +
      (c.value !== null ? "; median " + m.lower + " " + m.fmt(c.value) : "") + (failNote(c.fails) ? "; failed: " + failNote(c.fails) : "") +
      ". Click for its instances.";
  }
  function drill(label) {
    S.group = "instance"; S.filter = label.toLowerCase(); filter.value = label;
    render();
    document.getElementById("cases").scrollIntoView();
  }
  function openItem(it, i, grouped) { if (grouped) { drill(it.label); } else { openCase(it.cases[0], i); } }

  function renderCases(sel) {
    var shown = ENG.map(function (e, i) { return i; }).filter(function (i) { return S.on[i]; });
    var res = caseItems(sel, shown), m = METRICS[S.metric];
    groupSeg.node.hidden = !hasInstances(sel);
    var per = res.grouped ? " (per template: the median over its correct instances; failed instances counted, e.g. 2T)" : "";
    if (S.view === "bars") {
      casesBox.hidden = true; barsBox.hidden = false; barsLegend.hidden = false;
      renderBarsLegend(shown, res.list.every(function (it) { return it.group; }));
      var hatched = shown.filter(function (i) { return ENG[i].dash; }).map(function (i) { return ENG[i].label; });
      casesLegend.textContent = "One bar per engine shown, in the order of the chips, on a logarithmic scale: the " + m.lower +
        " of each query answered correctly" + per + ". Black tick: the best bar of the query; W wrong answers, E error, T timeout (120 s)" +
        (hatched.length ? "; hatched: " + hatched.join(", ") : "") + ". Hover a bar for its measures; click a bar or a name (blue, underlined) for the details and the query" +
        (res.grouped ? " (for a template, its instances)." : ".");
      renderBars(res, shown);
    } else {
      barsBox.hidden = true; barsLegend.hidden = true; casesBox.hidden = false;
      casesLegend.textContent = "The " + m.lower + " of each query answered correctly" + per + "; bold: the best of the row among the engines shown; " +
        "W wrong answers, E error, T timeout (120 s). Hover a cell for its measures and why it failed; click a query or a cell for the details and the query" +
        (res.grouped ? " (for a template, its instances)." : ".");
      renderTable(res, shown);
    }
  }

  function renderTable(res, shown) {
    var m = METRICS[S.metric];
    var head = el("tr", {}, [el("th", {scope: "col", "class": "l sticky", text: !res.grouped ? "Query" : res.list.some(function (it) { return !it.group; }) ? "Query or template" : "Template"})]);
    shown.forEach(function (i) { head.appendChild(el("th", {scope: "col", "class": "r"}, [swatch(ENG[i], 16), el("br"), ENG[i].label])); });
    var t = el("table", {}, [el("thead", {}, [head])]), tb = el("tbody");
    res.list.forEach(function (it) {
      var open = el("button", {type: "button", "class": "linkish", text: it.label + (it.group ? " (" + it.cases.length + ")" : ""),
                               title: it.group ? "The instances of " + it.label : "Details and query of " + it.label});
      open.addEventListener("click", function () { openItem(it, -1, it.group); });
      var tr = el("tr", {}, [el("th", {scope: "row", "class": "l sticky"}, [open])]);
      shown.forEach(function (i) {
        var c = it.cells[i];
        if (!c.n) { tr.appendChild(el("td", {"class": "r muted", text: "–"})); return; }
        var note = failNote(c.fails), cls, txt;
        if (c.value !== null) { txt = m.fmt(c.value) + (note ? " (" + note + ")" : ""); cls = c.value === it.best ? " best" : ""; }
        else { txt = it.group ? note : LETTER[dominant(c.fails)]; cls = " o-" + dominant(c.fails); }
        var td = el("td", {"class": "r" + cls, text: txt});
        td.title = cellTitle(it, i, c, it.group);
        td.addEventListener("click", function () { openItem(it, i, it.group); });
        tr.appendChild(td);
      });
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    casesBox.innerHTML = "";
    casesBox.appendChild(t);
  }

  // The legend of the bars: the fill of each engine shown, the best bar, and the failures
  function barSwatch(i) {
    var s = sv("svg", {width: 14, height: 12, "aria-hidden": "true"});
    if (ENG[i].dash) {
      var pat = sv("pattern", {id: "legend-hatch-" + i, width: 4, height: 4, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"});
      pat.appendChild(sv("rect", {width: 4, height: 4, fill: "#ffffff"}));
      pat.appendChild(sv("rect", {width: 4, height: 4, fill: ENG[i].color, "fill-opacity": 0.3}));
      pat.appendChild(sv("line", {x1: 1, y1: 0, x2: 1, y2: 4, stroke: ENG[i].color, "stroke-width": 2}));
      var defs = sv("defs"); defs.appendChild(pat); s.appendChild(defs);
    }
    s.appendChild(sv("rect", {x: 1, y: 1, width: 12, height: 10, rx: 1.5, fill: ENG[i].dash ? "url(#legend-hatch-" + i + ")" : ENG[i].color}));
    return s;
  }
  function renderBarsLegend(shown, grouped) {
    barsLegend.innerHTML = "";
    shown.forEach(function (i) { barsLegend.appendChild(el("span", {}, [barSwatch(i), ENG[i].label])); });
    var tick = sv("svg", {width: 14, height: 12, "aria-hidden": "true"});
    tick.appendChild(sv("rect", {x: 3, y: 4, width: 8, height: 8, fill: "#8b8b86"}));
    tick.appendChild(sv("line", {x1: 2, x2: 12, y1: 2.5, y2: 2.5, stroke: "currentColor", "stroke-width": 1.5}));
    barsLegend.appendChild(el("span", {"class": "sep"}, [tick, "best bar of the query"]));
    if (repsShown() > 1 && !grouped) {
      var wh = sv("svg", {width: 14, height: 12, "aria-hidden": "true"});
      [["7", "1", "7", "11"], ["4", "1", "10", "1"], ["4", "11", "10", "11"]].forEach(function (l) {
        wh.appendChild(sv("line", {x1: l[0], y1: l[1], x2: l[2], y2: l[3], stroke: "currentColor", "stroke-width": 1.2}));
      });
      barsLegend.appendChild(el("span", {}, [wh, "smallest to largest of the " + repsShown() + " runs" + (S.fed < 0 ? " of " + FEDS.filter(function (f, k) { return REPS[k] > 1; }).join(", ") : "") + " (bar: median run)"]));
    }
    [["w", "wrong answers"], ["e", "error"], ["t", "timeout"]].forEach(function (o) {
      barsLegend.appendChild(el("span", {}, [el("span", {"class": "fail", style: "background:" + TINT[o[0]], text: LETTER[o[0]]}), o[1]]));
    });
  }

  function renderBars(res, shown) {
    // vertical bars: one group per case (or template), one bar per engine shown; wider than its box, it scrolls
    var m = METRICS[S.metric], avail = Math.max(340, Math.min(900, barsBox.clientWidth - 16 || 900));
    var M = {l: 62, r: 12, t: 14, b: 0}, n = Math.max(1, res.list.length), k0 = shown.length;
    var bw = Math.max(7, Math.min(14, Math.floor(((avail - M.l - M.r) / n - 8) / Math.max(1, k0))));
    var groupW = k0 * bw + 8, W = Math.max(avail, M.l + n * groupW + M.r);
    var rotate = groupW < 44 || res.list.some(function (it) { return it.label.length > 5; });
    M.b = rotate ? 64 : 40;
    var H = 380, hi = m.floor * 10;
    res.list.forEach(function (it) { shown.forEach(function (i) { if (it.cells[i].value !== null) { hi = Math.max(hi, it.cells[i].value); } }); });
    hi *= 1.3;
    // the axis starts half a decade below the resolution, so that a value at the resolution (1 call) still has a bar
    var y = logScale(m.floor / 3, hi, H - M.b, M.t), base = H - M.b;
    var svg = sv("svg", {viewBox: "0 0 " + W + " " + H, role: "img",
                         "aria-label": "Bar chart: " + m.label + " of every query and engine, " + scope()});
    if (W > avail) { svg.style.width = W + "px"; svg.style.maxWidth = "none"; }
    var defs = sv("defs");
    shown.forEach(function (i) {
      if (!ENG[i].dash) { return; }
      var pat = sv("pattern", {id: "hatch-" + i, width: 4, height: 4, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)"});
      pat.appendChild(sv("rect", {width: 4, height: 4, fill: ENG[i].color, "fill-opacity": 0.3}));
      pat.appendChild(sv("line", {x1: 1, y1: 0, x2: 1, y2: 4, stroke: ENG[i].color, "stroke-width": 2}));
      defs.appendChild(pat);
    });
    svg.appendChild(defs);
    res.list.forEach(function (it, k) {
      if (k % 2) { svg.appendChild(sv("rect", {x: M.l + k * groupW, y: M.t, width: groupW, height: base - M.t, fill: "#f6f6f3"})); }
    });
    decades(m.floor, hi).forEach(function (v) {
      svg.appendChild(sv("line", {x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), stroke: GRID}));
      svg.appendChild(text(M.l - 8, y(v) + 4, m.tick(v), {"text-anchor": "end"}));
    });
    svg.appendChild(sv("line", {x1: M.l, x2: W - M.r, y1: base, y2: base, stroke: MUTED}));
    svg.appendChild(text(14, (M.t + base) / 2, m.axis, {"text-anchor": "middle", fill: INK, transform: "rotate(-90 14 " + (M.t + base) / 2 + ")"}));
    res.list.forEach(function (it, k) {
      var x0 = M.l + k * groupW + 4, cx = M.l + k * groupW + groupW / 2;
      // the name of the case is a link: its details and query (a template: its instances)
      var what = it.group ? "The instances of " + it.label : "Details and query of " + it.label;
      var label = text(cx, base + 14, it.label + (it.group ? " (" + it.cases.length + ")" : ""),
                       rotate ? {"text-anchor": "end", transform: "rotate(-55 " + cx + " " + (base + 10) + ")"} : {"text-anchor": "middle"});
      label.setAttribute("class", "case-link");
      label.setAttribute("tabindex", "0");
      label.setAttribute("role", "link");
      label.setAttribute("aria-label", what);
      var hint = sv("title"); hint.textContent = what; label.appendChild(hint);
      label.addEventListener("click", function () { openItem(it, -1, it.group); });
      label.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); openItem(it, -1, it.group); } });
      svg.appendChild(label);
      shown.forEach(function (i, j) {
        var c = it.cells[i], x = x0 + j * bw;
        if (!c.n) { return; }
        if (c.value !== null) {
          var top = y(c.value);
          svg.appendChild(sv("rect", {x: x + 0.5, y: top, width: bw - 1, height: Math.max(1, base - top), rx: 1.5,
                                      fill: ENG[i].dash ? "url(#hatch-" + i + ")" : ENG[i].color}));
          if (c.value === it.best) { svg.appendChild(sv("line", {x1: x - 0.5, x2: x + bw + 0.5, y1: top - 1.5, y2: top - 1.5, stroke: INK, "stroke-width": 1.5})); }
          var rg = !it.group && c.row ? runRange(c.row) : null;
          if (rg && y(rg[0]) - y(rg[1]) >= 2) {  // the spread of the repetitions
            var mid = x + bw / 2, cap = Math.max(2, bw / 3);
            svg.appendChild(sv("line", {x1: mid, x2: mid, y1: y(rg[0]), y2: y(rg[1]), stroke: INK, "stroke-width": 1}));
            svg.appendChild(sv("line", {x1: mid - cap, x2: mid + cap, y1: y(rg[1]), y2: y(rg[1]), stroke: INK, "stroke-width": 1}));
            svg.appendChild(sv("line", {x1: mid - cap, x2: mid + cap, y1: y(rg[0]), y2: y(rg[0]), stroke: INK, "stroke-width": 1}));
          }
        } else {  // no correct case: a tinted box with the failure at the base
          var o = dominant(c.fails);
          svg.appendChild(sv("rect", {x: x + 0.5, y: base - 10, width: bw - 1, height: 10, rx: 1, fill: TINT[o]}));
          svg.appendChild(text(x + bw / 2, base - 2.5, LETTER[o], {"font-size": 7, "font-weight": 600, fill: INK, "text-anchor": "middle"}));
        }
      });
    });
    barsBox.innerHTML = "";
    barsBox.appendChild(svg);
    var tip = tooltip(barsBox);
    function at(ev) {
      var r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width;
      var k = Math.floor((sx - M.l) / groupW), j = Math.floor((sx - M.l - k * groupW - 4) / bw);
      if (k < 0 || k >= res.list.length || j < 0 || j >= shown.length) { return null; }
      return {it: res.list[k], i: shown[j]};
    }
    svg.addEventListener("pointermove", function (ev) {
      var a = at(ev);
      if (!a || !a.it.cells[a.i].n) { tip.hide(); return; }
      var box = barsBox.getBoundingClientRect();
      tip.show(esc(cellTitle(a.it, a.i, a.it.cells[a.i], a.it.group)).replace(/\n/g, "<br>"),
               ev.clientX - box.left + barsBox.scrollLeft, ev.clientY - box.top);
    });
    svg.addEventListener("pointerleave", function () { tip.hide(); });
    svg.addEventListener("click", function (ev) { var a = at(ev); if (a && a.it.cells[a.i].n) { openItem(a.it, a.i, a.it.group); } });
    svg.style.cursor = "pointer";
  }

  render();
  if (S.q && S.fed >= 0) {  // an address with a query: open it in the formulation of the address
    var asked = formsOf[S.fed].filter(function (f) { return SWITCH[f] === S.form; })[0];
    if (asked) { openCase({fed: S.fed, form: asked, q: S.q}); }
  }
  var resized = null, lastWidth = root.clientWidth;
  window.addEventListener("resize", function () {
    clearTimeout(resized);
    resized = setTimeout(function () {
      if (root.clientWidth !== lastWidth) { lastWidth = root.clientWidth; var sel = selection(); renderCactus(sel); renderPair(sel); renderCases(sel); }
    }, 150);
  });
}());
