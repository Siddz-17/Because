// Code and config rules in the browser: the same check language as the CLI (checks.py).
// The CLI reads real syntax trees; here comments and strings are blanked out first, then calls
// and constants are found on the remaining code. Results match the CLI on ordinary code.
(function () {
  const OPS = {
    "==": (a, b) => JSON.stringify(a) === JSON.stringify(b), "!=": (a, b) => JSON.stringify(a) !== JSON.stringify(b),
    "<": (a, b) => a < b, "<=": (a, b) => a <= b, ">": (a, b) => a > b, ">=": (a, b) => a >= b,
    contains: (a, b) => a != null && (Array.isArray(a) ? a.some(x => JSON.stringify(x) === JSON.stringify(b)) : String(a).includes(b)),
  };
  const RX = {
    call: /^\s*(calls|never-calls)\s*:\s*([\w.$:]+)\s+in\s+(\S+)\s*$/,
    arg: /^\s*arg\s*:\s*([\w.]+)\(\s*(\w+)\s*(?:(==|!=|<=|>=|<|>|contains)\s*(.+?))?\s*\)\s+in\s+(\S+)\s*$/,
    value: /^\s*value\s*:\s*([\w.]+)\s*(==|!=|<=|>=|<|>|contains)\s*(.+?)\s+in\s+(\S+)\s*$/,
    config: /^\s*config\s*:\s*(\S+)\s+(?:(exists|absent)|(==|!=|<=|>=|<|>|contains)\s+(.+?))\s+in\s+(\S+)\s*$/,
  };

  // Blank out comments and string contents (keeping line numbers and quote marks).
  function strip(text, path) {
    const hash = /\.(py|rb|sh|ya?ml|tf|toml)$|Dockerfile/.test(path), slash = !/\.py$/.test(path);
    let out = "", i = 0;
    const n = text.length;
    while (i < n) {
      const c = text[i], two = text.slice(i, i + 2), three = text.slice(i, i + 3);
      if (slash && two === "//") { while (i < n && text[i] !== "\n") i++; continue; }
      if (slash && two === "/*") { i += 2; while (i < n && text.slice(i, i + 2) !== "*/") { out += text[i] === "\n" ? "\n" : " "; i++; } i += 2; continue; }
      if (hash && c === "#") { while (i < n && text[i] !== "\n") i++; continue; }
      if (three === '"""' || three === "'''") {
        out += three; i += 3; while (i < n && text.slice(i, i + 3) !== three) { out += text[i] === "\n" ? "\n" : " "; i++; } out += three; i += 3; continue;
      }
      if (c === '"' || c === "'" || c === "`") {
        out += c; i++;
        while (i < n && text[i] !== c && text[i] !== "\n") { if (text[i] === "\\") { out += " "; i++; } out += " "; i++; }
        out += c; i++; continue;
      }
      out += c; i++;
    }
    return out;
  }

  function calls(text, path) {
    const code = strip(text, path), out = [];
    const rx = /(?:\bnew\s+)?([A-Za-z_$][\w$]*(?:\s*(?:\.|::|\?\.)\s*[A-Za-z_$][\w$]*)*)\s*!?\s*\(/g;
    const KW = new Set(["if", "for", "while", "switch", "return", "function", "catch", "def", "class", "elif", "with", "fn", "func", "await", "typeof"]);
    let m;
    while ((m = rx.exec(code))) {
      const callee = m[1].replace(/\s+/g, "").replace(/::|\?\./g, ".");
      if (KW.has(callee)) continue;
      const before = code.slice(Math.max(0, m.index - 12), m.index);
      if (/\b(def|function|func|fn|class)\s+$/.test(before)) continue; // a definition, not a call
      out.push({ callee, line: code.slice(0, m.index).split("\n").length, index: m.index + m[0].length - 1 });
    }
    return out;
  }
  const matches = (callee, want) => callee === want || callee.endsWith("." + want);

  // Constants and arithmetic only; never evaluates code.
  function literal(src) {
    const t = String(src).trim();
    if (/^(None|null|~)$/.test(t)) return null;
    if (/^(True|true)$/.test(t)) return true;
    if (/^(False|false)$/.test(t)) return false;
    const arith = t.replace(/_/g, "");
    if (/^[\d\s+\-*/().]+$/.test(arith) && /\d/.test(arith)) {
      try { return arith2(arith); } catch { /* fall through */ }
    }
    try { return jsyaml.load(t); } catch { return t; }
  }
  function arith2(s) { // tiny recursive-descent parser for + - * / ** and parentheses
    let i = 0;
    const peek = () => s[i], ws = () => { while (s[i] === " ") i++; };
    function num() { ws(); if (peek() === "(") { i++; const v = expr(); ws(); i++; return v; } if (peek() === "-") { i++; return -num(); } const m = s.slice(i).match(/^\d+(\.\d+)?/); if (!m) throw 0; i += m[0].length; return Number(m[0]); }
    function pow() { let v = num(); ws(); if (s.slice(i, i + 2) === "**") { i += 2; v = v ** pow(); } return v; }
    function term() { let v = pow(); for (;;) { ws(); const c = peek(); if (c === "*" && s[i + 1] !== "*") { i++; v *= pow(); } else if (c === "/") { i++; v /= pow(); } else return v; } }
    function expr() { let v = term(); for (;;) { ws(); const c = peek(); if (c === "+") { i++; v += term(); } else if (c === "-") { i++; v -= term(); } else return v; } }
    const v = expr(); ws(); if (i !== s.length) throw 0; return v;
  }

  function valueOf(text, path, name) {
    const last = name.split(".").pop().replace(/[$]/g, "\\$");
    const re = new RegExp(`^[ \\t]*(?:export\\s+)?(?:(?:pub\\s+)?const|let|var|final|static|val)?\\s*(?:[\\w<>\\[\\]]+\\s+)?${last}\\s*(?::[^=\\n]+)?=\\s*([^;\\n]+)`, "m");
    const m = text.match(re);
    if (!m) return undefined;
    let raw = m[1].trim().replace(/,$/, "");
    if (/\.py$/.test(path)) raw = raw.split("#")[0].trim();
    const v = literal(raw);
    return typeof v === "string" && v === raw && !/^["'].*["']$/.test(raw) ? undefined : v;
  }

  function argsOf(code, open) { // text between the parentheses starting at `open`
    let depth = 0, j = open;
    for (; j < code.length; j++) { if (code[j] === "(") depth++; else if (code[j] === ")" && --depth === 0) break; }
    return code.slice(open + 1, j);
  }

  function walk(node, keys) {
    if (!keys.length) return [node];
    const [k, ...rest] = keys;
    if (k === "*") { const items = Array.isArray(node) ? node : node && typeof node === "object" ? Object.values(node) : []; return items.flatMap(x => walk(x, rest)); }
    if (node && typeof node === "object" && !Array.isArray(node)) {
      for (const cand of [k, k === "on" ? "true" : null]) if (cand != null && cand in node) return walk(node[cand], rest);
      return [];
    }
    if (Array.isArray(node) && /^\d+$/.test(k)) return node.length > +k ? walk(node[+k], rest) : [];
    return [];
  }

  // run(check, files: [{path, text}]) -> {ok, ev} or null when the check is not a code/config rule
  function run(check, files) {
    let m = check.match(RX.call);
    if (m) {
      const [, kind, name] = m, hits = [];
      for (const f of files) {
        for (const c of calls(f.text, f.path)) if (matches(c.callee, name)) { hits.push(`${f.path}:${c.line}: calls ${c.callee}`); if (kind === "calls" || hits.length >= 3) break; }
        if ((kind === "calls" && hits.length) || hits.length >= 3) break;
      }
      return kind === "never-calls" ? { ok: !hits.length, ev: hits } : { ok: !!hits.length, ev: hits.length ? [] : [`nothing in ${m[3]} calls ${name}`] };
    }
    m = check.match(RX.arg);
    if (m) {
      const [, name, kw, op, lit] = m, want = op ? literal(lit) : undefined, bad = []; let seen = 0;
      for (const f of files.filter(f => f.path.endsWith(".py"))) {
        const code = strip(f.text, f.path);
        for (const c of calls(f.text, f.path)) {
          if (!matches(c.callee, name)) continue;
          seen++;
          const args = f.text.slice(c.index + 1, c.index + 1 + argsOf(code, c.index).length);
          const km = args.match(new RegExp(`\\b${kw}\\s*=\\s*([^,)]+)`));
          if (!km) { bad.push(`${f.path}:${c.line}: ${c.callee}(...) does not pass ${kw}`); continue; }
          if (op) { const v = literal(km[1].trim()); const isConst = !/^[A-Za-z_][\w.]*$/.test(km[1].trim()) || /^(None|True|False)$/.test(km[1].trim()); if (isConst && !OPS[op](v, want)) bad.push(`${f.path}:${c.line}: ${c.callee}(${kw}=${km[1].trim()}), expected ${kw} ${op} ${lit}`); }
        }
      }
      return seen ? { ok: !bad.length, ev: bad.slice(0, 3) } : { ok: false, ev: [`no call to ${name} found in ${m[5]}`] };
    }
    m = check.match(RX.value);
    if (m) {
      const [, name, op, lit, glob] = m, want = literal(lit);
      if (!files.length) return { ok: false, ev: [`${glob} not found`] };
      for (const f of files) {
        const v = valueOf(f.text, f.path, name);
        if (v === undefined) continue;
        const ok = OPS[op](v, want);
        return { ok, ev: ok ? [] : [`${f.path}: ${name} is ${JSON.stringify(v)}, expected ${op} ${lit}`] };
      }
      return { ok: false, ev: [`${name} is not assigned a constant in ${glob}`] };
    }
    m = check.match(RX.config);
    if (m) {
      const [, key, existence, op, lit, glob] = m, want = op ? literal(lit) : undefined, bad = []; let found = false;
      if (!files.length) return { ok: false, ev: [`${glob} not found`] };
      for (const f of files) {
        let docs; try { docs = f.path.endsWith(".json") ? [JSON.parse(f.text)] : jsyaml.loadAll(f.text).filter(d => d != null); } catch (e) { bad.push(`${f.path}: can't read (${e.message})`); continue; }
        const vals = docs.flatMap(d => walk(d, key.split(".")));
        found = found || vals.length > 0;
        if (existence === "absent") { if (vals.length) bad.push(`${f.path}: ${key} is set`); }
        else if (existence === "exists") { if (!vals.length) bad.push(`${f.path}: ${key} is not set`); }
        else for (const v of vals) if (!OPS[op](v, want)) bad.push(`${f.path}: ${key} is ${JSON.stringify(v)}, expected ${op} ${lit}`);
      }
      if (op && !found) bad.push(`${key} not found in ${glob}`);
      return { ok: !bad.length, ev: bad.slice(0, 3) };
    }
    return null;
  }
  const glob = check => { for (const k of ["call", "arg", "value", "config"]) { const m = check.match(RX[k]); if (m) return m[m.length - 1]; } return null; };
  window.Rules = { run, glob, calls, strip, literal, valueOf };
})();
