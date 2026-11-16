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
