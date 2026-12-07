// because. in the browser: loads a repo (the demo or a folder you pick), rebuilds its decision
// vault as a graph in Relate's WebAssembly engine, and runs check / why / intent / record / query.
// Nothing leaves the page.
import { embed, DIM } from "./embed.js";

const $ = s => document.querySelector(s);
const esc = x => String(x ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const REL = new Set(["ANCHORED_TO", "REJECTED", "SUPERSEDES", "DEPENDS_ON", "CONFLICTS_WITH", "ABOUT"]);
const SKIP = /(^|\/)(\.git|node_modules|\.venv|venv|__pycache__|dist|build|\.relate)(\/|$)/;
const RANK = { VIOLATED: 0, ORPHANED: 1, AT_RISK: 2, VALID: 3 };
const GUIDE = "When a decision and the code disagree, follow the code and report the mismatch. Don't re-propose a rejected alternative without addressing its reason.";

const S = { relate: null, db: null, name: "", demo: false, files: new Map(), cache: new Map(), judged: [], byId: {}, ready: false };

// ---------------------------------------------------------------- engine
// Relate's WebAssembly engine: the copy shipped beside this page, or the same npm release from jsDelivr.
const ENGINES = ["./relate/relate.js", "https://cdn.jsdelivr.net/npm/@relate/relate-wasm@1.5.0/relate.js"];
async function engine() {
  if (!S.relate) {
    let last;
    for (const url of ENGINES) { try { const m = await import(url); await m.default(); S.relate = m; break; } catch (e) { last = e; } }
    if (!S.relate) throw last;
  }
  S.db?.free?.(); S.db = new S.relate.RelateDb();
}
function q(cypher, params) {
  const env = JSON.parse(S.db.execute(cypher, params ? JSON.stringify(params) : null));
  if (env.error) throw new Error(typeof env.error === "string" ? env.error : JSON.stringify(env.error));
  return env.rows || [];
}
function qRaw(cypher) { return JSON.parse(S.db.execute(cypher, null)); }

// ---------------------------------------------------------------- files
async function text(path) {
  if (S.cache.has(path)) return S.cache.get(path);
  const f = S.files.get(path); if (f == null) return null;
  let t;
  if (typeof f === "string") t = f;
  else if (f.url) { try { const r = await fetch(f.url); t = r.ok ? await r.text() : ""; } catch { t = ""; } }
  else t = f.size > 2e6 ? "" : await f.text();
  S.cache.set(path, t); return t;
}
// fetch many files at once (GitHub imports read lazily; this keeps checks fast)
async function prefetch(paths, n = 8) {
  const todo = paths.filter(p => !S.cache.has(p) && S.files.get(p)?.url);
  for (let i = 0; i < todo.length; i += n) {
    if (todo.length > 16) setBusy(`Reading files from GitHub: ${Math.min(i + n, todo.length)} of ${todo.length}…`);
    await Promise.all(todo.slice(i, i + n).map(text));
  }
}
const exists = p => S.files.has(p) || [...S.files.keys()].some(k => k.startsWith(p + "/"));
function globRx(glob) {
  let r = ""; for (let i = 0; i < glob.length; i++) {
    const c = glob[i];
    if (c === "*" && glob[i + 1] === "*") { if (glob[i + 2] === "/") { r += "(?:.*/)?"; i += 2; } else { r += ".*"; i++; } }
    else if (c === "*") r += "[^/]*"; else if (c === "?") r += "[^/]"; else r += c.replace(/[.+^${}()|[\]\\]/g, "\\$&");
  }
  return new RegExp("^" + r + "$");
}
function pyRx(p) { let flags = ""; if (p.startsWith("(?i)")) { p = p.slice(4); flags = "i"; } return new RegExp(p, flags); }

// ---------------------------------------------------------------- vault -> Relate
function parseNote(path, body) {
  const m = body.match(/^---\r?\n([\s\S]*?)\r?\n---/); if (!m) return null;
  const fm = jsyaml.load(m[1]) || {};
  const rest = path.slice(".because/".length, -3), slash = rest.indexOf("/");
  const label = rest.slice(0, slash), key = rest;
  const props = {}, rels = [];
  for (const [k, v] of Object.entries(fm)) {
    if (REL.has(k)) { for (const e of [].concat(v || [])) { const t = typeof e === "string" ? e : e.target; const tm = String(t || "").match(/\[\[(.+?)\]\]/); if (tm) { const p = typeof e === "string" ? {} : Object.fromEntries(Object.entries(e).filter(([x]) => x !== "target").map(([x, y]) => [x, y instanceof Date ? y.toISOString() : y])); rels.push({ type: k, a: key, b: tm[1], props: p }); } } }
    else props[k] = v instanceof Date ? v.toISOString() : (v && typeof v === "object" && !Array.isArray(v) ? JSON.stringify(v) : v);
  }
  const tail = body.slice(m[0].length).trim(); if (tail) props.body = tail;
  props._key = key; props._file = path;
  return { label, props, rels };
}
async function buildGraph() {
  await engine();
  const notes = [];
  await prefetch([...S.files.keys()].filter(p => p.startsWith(".because/") && p.endsWith(".md")));
  for (const p of S.files.keys()) if (p.startsWith(".because/") && p.endsWith(".md") && !/(^|\/)(index|log)\.md$/.test(p)) {
    try { const n = parseNote(p, await text(p)); if (n && n.label !== "Meta") notes.push(n); } catch (e) { console.warn("note", p, e); }
  }
  const byLabel = {}; for (const n of notes) (byLabel[n.label] ||= []).push(n.props);
  for (const [label, rows] of Object.entries(byLabel)) if (/^[A-Za-z_]+$/.test(label)) q(`UNWIND $rows AS r CREATE (n:${label}) SET n = r`, { rows });
  const byType = {}; for (const n of notes) for (const r of n.rels) (byType[r.type] ||= []).push(r);
  for (const [t, rows] of Object.entries(byType)) q(`UNWIND $rows AS r MATCH (a {_key: r.a}), (b {_key: r.b}) CREATE (a)-[x:${t}]->(b) SET x = r.props`, { rows });
  const docs = q(`MATCH (d:Decision) RETURN 'decision' AS kind, d.id AS did, d.state AS state, d.title AS title, d.choice AS choice, d.rationale AS why
                  UNION ALL MATCH (d:Decision)-[:REJECTED]->(a:Alternative) RETURN 'rejected' AS kind, d.id AS did, d.state AS state, d.title AS title, a.text AS choice, a.reason AS why`);
  q(`CREATE VECTOR INDEX doc_vec IF NOT EXISTS FOR (x:Doc) ON (x.v) WITH [x.kind] OPTIONS {indexConfig: {\`vector.dimensions\`: ${DIM}}}`);
  if (docs.length) q(`UNWIND $d AS d CREATE (x:Doc {kind: d.kind, did: d.did, state: d.state, title: d.title, choice: d.choice, why: d.why}) SET x.v = vector(d.v, ${DIM}, FLOAT32)`,
    { d: docs.map(d => ({ ...d, v: embed(d.kind === "decision" ? `${d.title}. ${d.choice}. ${d.why}` : d.choice) })) });
  return notes.length;
}

// ---------------------------------------------------------------- validity
function loadDecisions() {
  return q(`MATCH (d:Decision)
    OPTIONAL MATCH (d)-[a:ANCHORED_TO]->(p:Path)
    WITH d, collect(CASE WHEN p IS NULL THEN NULL ELSE {path: p.path, symbol: a.symbol} END) AS anchors
    OPTIONAL MATCH (d)-[:REJECTED]->(alt:Alternative)
    WITH d, anchors, collect(CASE WHEN alt IS NULL THEN NULL ELSE {text: alt.text, reason: alt.reason} END) AS rejected
    OPTIONAL MATCH (d)-[s:SUPERSEDES]->(old:Decision)
    WITH d, anchors, rejected, collect(CASE WHEN old IS NULL THEN NULL ELSE {id: old.id, title: old.title, reason: s.reason} END) AS replaced
    OPTIONAL MATCH (d)-[:DEPENDS_ON]->(dep:Decision)
    WITH d, anchors, rejected, replaced, collect(dep.id) AS depends_on
    OPTIONAL MATCH (d)-[:ABOUT]->(t:Topic)
    RETURN d.id AS id, d.title AS title, d.kind AS kind, d.severity AS severity, d.state AS state, d.choice AS choice,
           d.rationale AS why, d.context AS context, d.checks AS checks, d.source AS source, d._file AS file, coalesce(d.approval, 'approved') AS approval, d.approved_by AS approved_by,
           anchors, rejected, replaced, depends_on, collect(t.name) AS topics, d.recorded_at AS rec ORDER BY rec`);
}
const unsafePath = p => /^([\/\\~]|[A-Za-z]:)/.test(p) || p.split(/[\/\\]/).includes("..");
async function runCheck(check) {
  const codeGlob = Rules.glob(check);
  if (codeGlob) {
    if (unsafePath(codeGlob)) return { check, ok: false, ev: [`unsafe path ${codeGlob}: paths must stay inside the repository`] };
    const g = globRx(codeGlob);
    const matched = [...S.files.keys()].sort().filter(p => g.test(p) && !SKIP.test(p) && !p.startsWith(".because/"));
    await prefetch(matched);
    const files = []; for (const p of matched) files.push({ path: p, text: (await text(p)) || "" });
    const r = Rules.run(check, files);
    return { check, ok: r.ok, ev: r.ev };
  }
  let m = check.match(/^\s*(exists|missing)\s*:\s*(\S+)\s*$/);
  if (m && unsafePath(m[2])) return { check, ok: false, ev: [`unsafe path ${m[2]}: paths must stay inside the repository`] };
  if (m) { const e = exists(m[2]); const ok = m[1] === "exists" ? e : !e; return { check, ok, ev: ok ? [] : [`${m[2]} ${m[1] === "exists" ? "is missing" : "exists"}`] }; }
  m = check.match(/^\s*(absent|present)\s*:\s*(.+?)\s+in\s+(\S+)\s*$/);
  if (!m) return { check, ok: false, ev: ["can't parse this check"] };
  if (unsafePath(m[3])) return { check, ok: false, ev: [`unsafe path ${m[3]}: paths must stay inside the repository`] };
  let rx; try { rx = pyRx(m[2]); } catch { return { check, ok: false, ev: ["bad regular expression"] }; }
  const g = globRx(m[3]), hits = [];
  const matched = [...S.files.keys()].sort().filter(p => g.test(p) && !SKIP.test(p) && !p.startsWith(".because/"));
  await prefetch(matched);
  for (const p of matched) {
    const lines = (await text(p) || "").split("\n");
    for (let i = 0; i < lines.length; i++) if (rx.test(lines[i])) { hits.push(`${p}:${i + 1}: ${lines[i].trim().slice(0, 90)}`); if (m[1] === "present" || hits.length >= 3) break; }
    if ((m[1] === "present" && hits.length) || hits.length >= 3) break;
  }
  if (m[1] === "absent") return { check, ok: !hits.length, ev: hits };
  return { check, ok: !!hits.length, ev: hits.length ? [] : [`no match for /${m[2]}/ in ${m[3]}`] };
}
async function symbolExists(path, sym) {
  const t = await text(path); if (t == null) return false; if (!sym) return true;
  const last = sym.split(".").pop().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  if (path.endsWith(".py")) return new RegExp(`^\\s*(async\\s+def|def|class)\\s+${last}\\b|^\\s*${last}\\s*[:=]`, "m").test(t);
  return t.includes(sym);
}
async function judge() {
  const all = loadDecisions(), active = all.filter(d => d.state === "active");
  for (const d of active) {
    d.status = "VALID"; d.reasons = []; d.results = [];
    for (const a of d.anchors) {
      const label = a.symbol ? `${a.path}#${a.symbol}` : a.path;
      const ok = S.files.has(a.path) ? await symbolExists(a.path, a.symbol) : exists(a.path);
      if (!ok) { d.reasons.push(`anchor ${label} no longer exists`); if (d.status === "VALID") d.status = "ORPHANED"; }
    }
    for (const c of d.checks || []) { const r = await runCheck(c); d.results.push(r); if (!r.ok) { d.status = "VIOLATED"; d.reasons.push(`check failed: ${c}`); } }
  }
  const broken = new Set(active.filter(d => d.status === "VIOLATED" || d.status === "ORPHANED").map(d => d.id));
  const byId = Object.fromEntries(active.map(d => [d.id, d]));
  if (broken.size) for (const d of active) {  // breadth-first, cycle-safe, no hop limit
    if (broken.has(d.id)) continue;
    const prev = {}, seen = new Set([d.id]); let frontier = [d.id], hit = null;
    while (frontier.length && !hit) {
      const next = [];
      for (const i of frontier) for (const dep of (byId[i]?.depends_on || [])) {
        if (seen.has(dep)) continue; seen.add(dep); prev[dep] = i;
        if (broken.has(dep)) { hit = dep; break; } next.push(dep);
      }
      frontier = next;
    }
    if (hit) { const chain = [hit]; while (chain[chain.length - 1] !== d.id) chain.push(prev[chain[chain.length - 1]]);
      if (d.status === "VALID") d.status = "AT_RISK"; d.reasons.push("depends on broken decision: " + chain.reverse().join(" → ")); }
  }
  for (const d of active) {
    const sym = d.anchors.some(a => a.symbol), code = (d.checks || []).some(c => /^\s*(calls|never-calls|arg|value|config)\s*:/.test(c));
    d.confidence = sym && code ? "high" : (d.checks || []).length || sym ? "medium" : "low";
  }
  active.sort((a, b) => RANK[a.status] - RANK[b.status] || (a.severity === "hard" ? -1 : 1));
  S.judged = active; S.all = all; S.byId = Object.fromEntries(all.map(d => [d.id, d]));
  return active;
}

// ---------------------------------------------------------------- shared rendering
const pill = st => `<span class="pill s-${st}">${st.replace("_", " ").toLowerCase()}</span>`;
function card(d, open = false) {
  const res = (d.results || []).map(r => `<li class="${r.ok ? "pass" : "fail"}"><code>${esc(r.check)}</code>${r.ev.map(e => `<div class="ev">${esc(e)}</div>`).join("")}</li>`).join("");
  const down = downstream(d.id), files = [...new Set(down.flatMap(x => (S.byId[x.id]?.anchors || []).map(a => a.path)))];
  const tags = `${d.approval === "pending" ? `<span class="chip2">proposed by an agent</span>` : ""}${d.confidence ? `<span class="chip2" title="How much a valid status can be trusted">${d.confidence} confidence</span>` : ""}`;
  return `<details class="dcard" ${open ? "open" : ""}><summary>${pill(d.status || d.state)}<span class="did">${esc(d.id)}</span><span class="dtitle">${esc(d.title)}${tags}</span><span class="sev">${esc(d.kind)}, ${esc(d.severity)}</span></summary>
    <div class="dbody"><p><b>Choice.</b> ${esc(d.choice)}</p><p><b>Why.</b> ${esc(d.why)}</p>${d.context ? `<p class="mute">${esc(d.context)}</p>` : ""}
    ${(d.reasons || []).length ? `<ul class="reasons">${d.reasons.map(r => `<li>${esc(r)}</li>`).join("")}</ul>` : ""}
    ${res ? `<p class="lbl">Checks</p><ul class="checks">${res}</ul>` : ""}
    ${d.rejected.length ? `<p class="lbl">Rejected</p><ul class="rej">${d.rejected.map(r => `<li><b>${esc(r.text)}</b>: ${esc(r.reason)}</li>`).join("")}</ul>` : ""}
    ${d.replaced.length ? `<p class="lbl">What changed</p>${d.replaced.map(r => { const o = S.byId[r.id] || {}; return `<div class="cmp"><div class="was"><b>Before (${esc(r.id)})</b><br>${esc(o.choice || r.title)}</div><div><b>Now (${esc(d.id)})</b><br>${esc(d.choice)}</div></div><p class="mute">Reason: ${esc(r.reason)}</p>`; }).join("")}` : ""}
    ${down.length ? `<p class="lbl">If this breaks</p><p>${down.length} decision(s) build on it: ${down.map(x => `<b>${esc(x.id)}</b>${x.hops > 1 ? ` (${x.hops} steps away)` : ""}`).join(", ")}${files.length ? `. They govern ${files.map(f => `<code>${esc(f)}</code>`).join(" ")}` : ""}.</p>` : ""}
    <p class="meta">${d.anchors.map(a => `<code>${esc(a.symbol ? a.path + "#" + a.symbol : a.path)}</code>`).join(" ")}${d.depends_on.length ? ` · depends on ${d.depends_on.map(esc).join(", ")}` : ""}${d.source ? ` · ${esc(d.source)}` : ""}</p></div></details>`;
}

// everything that depends on `id`, directly or through others, with the number of steps
function downstream(id) {
  const all = S.all || [], out = [], seen = new Set([id]); let frontier = [id], hops = 0;
  while (frontier.length) {
    hops++; const next = [];
    for (const x of all) if (x.state === "active" && !seen.has(x.id) && (x.depends_on || []).some(dep => frontier.includes(dep))) { seen.add(x.id); out.push({ id: x.id, hops }); next.push(x.id); }
    frontier = next;
  }
  return out;
}

// ---------------------------------------------------------------- tabs
function renderCheck() {
  const j = S.judged, c = k => j.filter(d => d.status === k).length;
  $("#sum").innerHTML = j.length ? `<b>${c("VALID")}/${j.length}</b> decisions verified against the code${c("VIOLATED") ? ` · <span class="t-VIOLATED">${c("VIOLATED")} violated</span>` : ""}${c("ORPHANED") ? ` · <span class="t-ORPHANED">${c("ORPHANED")} orphaned</span>` : ""}${c("AT_RISK") ? ` · <span class="t-AT_RISK">${c("AT_RISK")} at risk</span>` : ""}` : "No active decisions yet.";
  const f = S.filter || (S.filter = { status: "ALL", text: "" });
  const statuses = ["VALID", "DRIFTED", "VIOLATED", "ORPHANED", "AT_RISK"].filter(k => c(k));
  if (f.status !== "ALL" && !statuses.includes(f.status)) f.status = "ALL";
  $("#filters").hidden = j.length < 4;
  const conf = k => j.filter(d => d.confidence === k).length, pending = j.filter(d => d.approval === "pending").length;
  const codeRules = j.reduce((n, d) => n + (d.checks || []).filter(c => /^\s*(calls|never-calls|arg|value|config)\s*:/.test(c)).length, 0);
  const textRules = j.reduce((n, d) => n + (d.checks || []).length, 0) - codeRules, unverifiable = j.filter(d => !d.anchors.length && !(d.checks || []).length).length;
  $("#health").hidden = !j.length;
  $("#health").innerHTML = j.length ? `<span>Rules: <b>${codeRules}</b> on code structure, <b>${textRules}</b> on text</span>
    <span>Verification confidence: <b>${conf("high")}</b> high, <b>${conf("medium")}</b> medium, <b>${conf("low")}</b> low</span>
    ${unverifiable ? `<span class="bad">${unverifiable} decision(s) nothing can verify</span>` : ""}${pending ? `<span>${pending} agent proposal(s) waiting for approval</span>` : ""}` : "";
  $("#statusChips").innerHTML = [["ALL", j.length], ...statuses.map(k => [k, c(k)])].map(([k, n]) =>
    `<button class="btn" type="button" data-status="${k}" aria-pressed="${f.status === k}">${k === "ALL" ? "All" : k.replace("_", " ").toLowerCase()} ${n}</button>`).join("");
  const needle = f.text.trim().toLowerCase();
  const hay = d => [d.id, d.title, d.choice, d.why, d.context, ...(d.anchors || []).map(a => a.path + "#" + (a.symbol || "")),
    ...(d.rejected || []).map(r => r.text + " " + r.reason)].join(" ").toLowerCase();
  const shown = j.filter(d => (f.status === "ALL" || d.status === f.status) && (!needle || hay(d).includes(needle)));
  if (!j.length) {
    $("#checkList").innerHTML = `<div class="empty"><p><b>No decision vault in this folder.</b></p><p>Record your first decision in the Record tab, or install the CLI (see below) and run <code>because init</code> in your repo.</p></div>`;
  } else if (!shown.length) {
    $("#checkList").innerHTML = `<div class="empty"><p>No decisions match. <button class="btn" type="button" id="clearFilter">Clear filters</button></p></div>`;
    $("#clearFilter").onclick = () => { f.status = "ALL"; f.text = ""; $("#dfind").value = ""; renderCheck(); };
  } else {
    $("#checkList").innerHTML = shown.map((d, i) => card(d, i === 0 && d.status !== "VALID")).join("");
  }
  breakBtn();
}
function breakBtn() { $("#breakBtn").hidden = !S.breakage; if (S.breakage) $("#breakBtn").textContent = S.broken ? "Revert the commit" : S.breakage.label; }
function renderGraph() {
  const s = $("#graph"), fig = s.parentElement, W = fig.clientWidth; if (!W || !S.ready) return;
  const all = S.all || [], ids = new Set(all.map(d => d.id));
  const out = Object.fromEntries(all.map(d => [d.id, [...d.depends_on, ...d.replaced.map(r => r.id)].filter(x => ids.has(x))]));
  const lvl = {}, seen = new Set();
  const depth = id => { if (id in lvl) return lvl[id]; if (seen.has(id)) return 0; seen.add(id); lvl[id] = out[id].length ? 1 + Math.max(...out[id].map(depth)) : 0; return lvl[id]; };
  all.forEach(d => depth(d.id));
  const maxL = Math.max(0, ...Object.values(lvl)), layers = [...Array(maxL + 1)].map(() => []);
  for (const d of all) layers[maxL - lvl[d.id]].push(d);               // dependents first, foundations last
  const pos = {}, narrow = W < 620, gap = 14, ch = narrow ? 74 : 58, nl = narrow ? 3 : 2;
  // order each layer by the average position of what it points to (fewer crossings)
  for (let pass = 0; pass < 2; pass++) for (const L of layers) L.sort((a, b) => { const m = d => { const xs = out[d.id].map(x => pos[x]?.o ?? 0); return xs.length ? xs.reduce((p, c) => p + c, 0) / xs.length : 0; }; return m(a) - m(b); }).forEach((d, i) => pos[d.id] = { o: i });
  let H, cw;
  if (!narrow) {
    const cols = layers.length; cw = Math.min(230, (W - 32 - gap * (cols - 1)) / cols); const colGap = cols > 1 ? (W - 32 - cw * cols) / (cols - 1) : 0;
    const rows = Math.max(...layers.map(l => l.length)); H = rows * (ch + 22) + 18;
    layers.forEach((L, c) => { const top = (H - L.length * (ch + 22) + 22) / 2; L.forEach((d, r) => pos[d.id] = { x: 16 + c * (cw + colGap), y: top + r * (ch + 22) }); });
  } else {
    cw = (W - 32 - gap) / 2; let y = 16;
    for (const L of layers) { L.forEach((d, i) => pos[d.id] = { x: 16 + (i % 2) * (cw + gap) + (L.length === 1 ? (cw + gap) / 2 : 0), y: y + Math.floor(i / 2) * (ch + 34) }); y += Math.ceil(L.length / 2) * (ch + 34) + 6; }
    H = y + 10;
  }
  fig.style.height = H + "px";
  const col = { VALID: "var(--ok)", VIOLATED: "var(--bad)", ORPHANED: "var(--orph)", AT_RISK: "var(--risk)", superseded: "#7c8b85", retired: "#7c8b85" };
  const st = d => S.judged.find(x => x.id === d.id)?.status || d.state;
  const per = Math.floor((cw - 24) / 6.9);
  const wrap = t => { const w = t.split(" "), lines = []; let i = 0; while (i < w.length && lines.length < nl) { let ln = ""; while (i < w.length && (ln + " " + w[i]).trim().length <= per) ln = (ln + " " + w[i++]).trim(); if (!ln) ln = w[i++].slice(0, per); lines.push(ln); } if (i < w.length) { const l = lines[lines.length - 1]; lines[lines.length - 1] = l.slice(0, per - 1).trimEnd() + "…"; } return lines; };
  let g = `<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="var(--mute)"/></marker></defs>`;
  for (const d of all) for (const t of out[d.id]) {
    const A = pos[d.id], B = pos[t], sup = d.replaced.some(r => r.id === t), hot = st(d) === "AT_RISK" && !sup;
    let x1, y1, x2, y2, path;
    if (!narrow) { x1 = A.x + cw; y1 = A.y + ch / 2; x2 = B.x - 3; y2 = B.y + ch / 2; const mx = (x1 + x2) / 2; path = `M${x1} ${y1}C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`; }
    else { x1 = A.x + cw / 2; y1 = A.y + ch; x2 = B.x + cw / 2; y2 = B.y - 3; const my = (y1 + y2) / 2; path = `M${x1} ${y1}C${x1} ${my} ${x2} ${my} ${x2} ${y2}`; }
    g += `<path d="${path}" fill="none" stroke="${hot ? "var(--risk)" : "var(--mute)"}" stroke-opacity="${hot ? .9 : .45}" stroke-width="${hot ? 2 : 1.4}" ${sup ? 'stroke-dasharray="3 4"' : hot ? 'stroke-dasharray="6 4"' : ""} marker-end="url(#ar)"/>`;
  }
  for (const d of all) {
    const p = pos[d.id], s2 = st(d), c = col[s2] || "var(--mute)", lines = wrap(d.title), faded = s2 === "superseded" || s2 === "retired";
    g += `<g class="gnode" data-id="${esc(d.id)}" tabindex="0" role="button" aria-label="${esc(d.id + " " + d.title + ", " + s2)}" opacity="${faded ? .6 : 1}">
      <rect x="${p.x}" y="${p.y}" width="${cw}" height="${ch}" rx="12" fill="var(--bg)" fill-opacity=".9" stroke="${c}" stroke-width="${s2 === "VALID" || faded ? 1.4 : 2.4}" ${faded ? 'stroke-dasharray="4 3"' : ""}/>
      <circle cx="${p.x + 13}" cy="${p.y + 14}" r="4.5" fill="${c}"/>
      <text x="${p.x + 23}" y="${p.y + 18}" font-size="11" font-weight="600" fill="var(--mute)">${esc(d.id)}${d.severity === "hard" ? " · hard" : ""}${faded ? " · " + s2 : ""}</text>
      ${lines.map((l, i) => `<text x="${p.x + 10}" y="${p.y + 35 + i * 15}" font-size="12" font-weight="600" fill="var(--ink)">${esc(l)}</text>`).join("")}</g>`;
  }
  s.innerHTML = all.length ? g : "";
  if (!all.length) $("#gDetail").innerHTML = `<p class="mute">No decisions to draw yet.</p>`;
  s.querySelectorAll(".gnode").forEach(el => { const open = () => { const d = S.judged.find(x => x.id === el.dataset.id) || S.byId[el.dataset.id]; $("#gDetail").innerHTML = card({ ...d, status: d.status || d.state, results: d.results || [], reasons: d.reasons || [] }, true); s.querySelectorAll(".gnode rect").forEach(r => r.removeAttribute("filter")); }; el.addEventListener("click", open); el.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }); });
}
function renderFiles() {
  const f = ($("#fileFilter").value || "").toLowerCase();
  const gov = new Set(); for (const d of S.judged) for (const a of d.anchors) gov.add(a.path);
  const list = [...S.files.keys()].filter(p => !p.startsWith(".because/") && !SKIP.test(p) && p.toLowerCase().includes(f)).sort().slice(0, 400);
  $("#fileList").innerHTML = list.map(p => `<button type="button" class="file ${p === S.sel ? "on" : ""}" data-p="${esc(p)}">${esc(p)}${[...gov].some(g => p === g || p.startsWith(g + "/")) ? '<span class="gov" title="has decisions"></span>' : ""}</button>`).join("") || `<p class="mute">No files match.</p>`;
  $("#fileList").querySelectorAll(".file").forEach(b => b.addEventListener("click", () => selectFile(b.dataset.p)));
}
async function selectFile(p) {
  S.sel = p; renderFiles();
  const gov = q(`UNWIND [$p] AS t MATCH (d:Decision {state: 'active'})-[:ANCHORED_TO]->(x:Path) WHERE t = x.path OR t STARTS WITH x.path + '/' RETURN DISTINCT d.id AS id`, { p }).map(r => r.id);
  const ds = S.judged.filter(d => gov.includes(d.id));
  $("#whyOut").innerHTML = `<h3 class="fname">${esc(p)}</h3>` + (ds.length ? `<p class="guide">${esc(GUIDE)}</p>` + ds.map((d, i) => card(d, i < 2)).join("") : `<p class="mute">No recorded decision governs this file.</p>`);
  const t = await text(p); $("#code").value = t ?? ""; $("#codeWrap").hidden = t == null;
}
function search(query, kind, k = 5) {
  const rows = q(`MATCH (x:Doc) SEARCH x IN (VECTOR INDEX doc_vec FOR $q WHERE x.kind = $k LIMIT $n) SCORE AS s RETURN x.did AS did, x.state AS state, x.title AS title, x.choice AS choice, x.why AS why, s`, { q: embed(query), k: kind, n: k });
  return rows.map(r => ({ ...r, score: 2 * r.s - 1 }));
}
function runIntent() {
  const intent = $("#intent").value.trim(), path = $("#intentPath").value.trim(); if (!intent) return;
  const rej = search(intent, "rejected").filter(h => h.score >= .27);
  const rel = search(intent, "decision").filter(h => h.score >= .27 && h.state === "active");
  const gov = path ? q(`UNWIND [$p] AS t MATCH (d:Decision {state: 'active'})-[:ANCHORED_TO]->(x:Path) WHERE t = x.path OR t STARTS WITH x.path + '/' RETURN DISTINCT d.id AS id`, { p: path }).map(r => r.id) : [];
  const hard = S.judged.filter(d => gov.includes(d.id) && d.severity === "hard");
  const v = rej.length ? "RECONSIDER" : hard.length ? "CONSTRAINED" : "CLEAR";
  const msg = rej.length ? `This looks like an approach already rejected in ${rej[0].did}: “${rej[0].choice}” was rejected because ${rej[0].why}.`
    : hard.length ? `${hard.length} hard constraint${hard.length > 1 ? "s" : ""} govern ${path}. Keep the change inside ${hard.length > 1 ? "them" : "it"}.` : "No rejected alternatives or hard constraints match this plan.";
  $("#intentOut").innerHTML = `<div class="verdict v-${v}"><b>${v.toLowerCase()}</b><p>${esc(msg)}</p></div>` +
    (rej.length ? `<p class="lbl">Rejected before</p><ul class="rej">${rej.map(h => `<li><b>${esc(h.choice)}</b>: ${esc(h.why)} <span class="mute">(${esc(h.did)}, match ${h.score.toFixed(2)})</span></li>`).join("")}</ul>` : "") +
    (hard.length ? `<p class="lbl">Hard constraints on ${esc(path)}</p>${hard.map(d => card(d)).join("")}` : "") +
    (rel.length ? `<p class="lbl">Related decisions</p><ul class="rej">${rel.map(h => `<li><b>${esc(h.did)}</b> ${esc(h.title)}</li>`).join("")}</ul>` : "");
}

// ---------------------------------------------------------------- record
function recordModel() {
  const v = id => $(id).value.trim(), lines = id => v(id).split("\n").map(x => x.trim()).filter(Boolean);
  return { title: v("#rTitle"), choice: v("#rChoice"), why: v("#rWhy"), kind: v("#rKind"), severity: v("#rSev"), anchors: lines("#rAnchors"), checks: lines("#rChecks"),
    rejected: lines("#rRejected").map(l => { const [t, ...r] = l.split("--"); return { text: t.trim(), reason: r.join("--").trim() }; }), topics: v("#rTopics").split(",").map(x => x.trim()).filter(Boolean), source: v("#rSource") };
}
function validate(m) {
  const e = [];
  if (!m.title) e.push("Add a title."); if (!m.choice) e.push("Say what was decided."); if (!m.why) e.push("Add the why. A decision without one is just a rule.");
  for (const c of m.checks) if (!/^\s*(absent|present)\s*:\s*.+?\s+in\s+\S+\s*$/.test(c) && !/^\s*(exists|missing)\s*:\s*\S+\s*$/.test(c)) e.push(`Check “${c}” should look like “absent: <regex> in <glob>”.`);
  for (const a of m.anchors) if (S.files.size && !exists(a.split("#")[0])) e.push(`Anchor ${a} isn't in this repo.`);
  for (const r of m.rejected) if (!r.reason) e.push(`Give a reason for rejecting “${r.text}” (write “option -- reason”).`);
  return e;
}
const shq = s => `'${s.replace(/'/g, `'\\''`)}'`;
function resetRecord() { document.querySelectorAll("#recForm input, #recForm textarea").forEach(el => el.value = ""); S.draftId = null; }
function renderRecord() {
  const m = recordModel();
  if (!m.title && !m.choice && !m.why) { $("#rErr").innerHTML = ""; $("#rOut").textContent = "Fill in the form and the command, commit message and note appear here."; $("#rFile").textContent = ""; return; }
  const errs = validate(m); $("#rErr").innerHTML = errs.map(e => `<li>${esc(e)}</li>`).join("");
  const id = "D-" + [...crypto.getRandomValues(new Uint8Array(3))].map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 5);
  S.draftId ||= id;
  const cli = ["because record", `--title ${shq(m.title)}`, `--choice ${shq(m.choice)}`, `--why ${shq(m.why)}`, `--kind ${m.kind}`, `--severity ${m.severity}`,
    ...m.anchors.map(a => `--anchor ${shq(a)}`), ...m.checks.map(c => `--check ${shq(c)}`), ...m.rejected.map(r => `--reject ${shq(r.text + " -- " + r.reason)}`), ...m.topics.map(t => `--topic ${shq(t)}`), m.source ? `--source ${shq(m.source)}` : ""].filter(Boolean).join(" \\\n  ");
  const trail = [`Decision: ${m.title}`, `Why: ${m.why}`, ...m.rejected.map(r => `Rejected: ${r.text} -- ${r.reason}`), ...m.checks.map(c => `Check: ${c}`), ...m.anchors.map(a => `Anchor: ${a}`), ...m.topics.map(t => `Topic: ${t}`), `Severity: ${m.severity}`, `Kind: ${m.kind}`].join("\n");
  const y = s => JSON.stringify(s ?? "");
  const note = ["---", "type: Decision", `id: ${S.draftId}`, `name: ${y(S.draftId + " " + m.title)}`, `title: ${y(m.title)}`, `kind: ${m.kind}`, `severity: ${m.severity}`, "state: active", `choice: ${y(m.choice)}`, `rationale: ${y(m.why)}`, `source: ${y(m.source)}`,
    m.checks.length ? "checks:\n" + m.checks.map(c => `  - ${y(c)}`).join("\n") : "checks: []", "---"].join("\n");
  S.out = { cli, trail, note }; $("#rOut").textContent = S.out[S.outTab || "cli"];
  $("#rFile").textContent = S.outTab === "note" ? `.because/Decision/${S.draftId} ${m.title || "untitled"}.md  (anchors, rejections and topics are added as links by the CLI, so prefer the command)` : S.outTab === "trail" ? "Paste at the end of a commit message, then run: because mine" : "Run in your repo after: pip install -e <because repo>";
}

// ---------------------------------------------------------------- query
const EXAMPLES = {
  "Decisions governing a file": "",
  "What depends on what (any depth)": "MATCH path = (d:Decision)-[:DEPENDS_ON*1..6]->(r:Decision)\nRETURN d.title AS decision, r.title AS builds_on, length(path) AS hops\nORDER BY hops",
  "Every rejected alternative": "MATCH (d:Decision)-[:REJECTED]->(a:Alternative)\nRETURN d.id AS id, a.text AS rejected, a.reason AS because",
  "Supersession history": "MATCH (n:Decision)-[s:SUPERSEDES]->(o:Decision)\nRETURN n.title AS now, o.title AS was, s.reason AS reason",
  "Topics by number of decisions": "MATCH (d:Decision)-[:ABOUT]->(t:Topic)\nRETURN t.name AS topic, count(d) AS decisions ORDER BY decisions DESC",
};
function runQuery() {
  const c = $("#cypher").value; if (/\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP)\b/i.test(c)) { $("#qOut").innerHTML = `<p class="err">This console is read-only. Use the Record tab to add decisions.</p>`; return; }
  const t0 = performance.now(), env = qRaw(c), ms = (performance.now() - t0).toFixed(1);
  if (env.error) { $("#qOut").innerHTML = `<p class="err">${esc(typeof env.error === "string" ? env.error : JSON.stringify(env.error))}</p>`; return; }
  const rows = env.rows || [], cols = env.columns || Object.keys(rows[0] || {});
  const cell = v => esc(typeof v === "object" && v !== null ? JSON.stringify(v) : v);
  $("#qOut").innerHTML = `<p class="mute">${rows.length} row${rows.length === 1 ? "" : "s"} in ${ms} ms, Relate WebAssembly</p><div class="scroll"><table><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows.slice(0, 200).map(r => `<tr>${cols.map(c => `<td>${cell(r[c])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}

// ---------------------------------------------------------------- loading
async function refresh(msg) {
  const wasBusy = !$("#busy").hidden && $("#busy").textContent;
  await judge(); S.ready = true;
  if (!wasBusy || /^Reading files/.test($("#busy").textContent)) setBusy("");
  renderCheck(); renderFiles(); renderGraph(); renderRecord(); renderChips(); renderQueryExamples();
  const n = q("MATCH (d:Decision) WITH count(d) AS d MATCH (a:Alternative) RETURN d, count(a) AS a")[0] || { d: 0, a: 0 };
  $("#status").innerHTML = `<b>${esc(S.name)}</b> · ${S.files.size} files · ${n.d} decisions · ${n.a} rejected alternatives${msg ? " · " + esc(msg) : ""}`;
  $("#anchorList").innerHTML = [...S.files.keys()].filter(p => !p.startsWith(".because/") && !SKIP.test(p)).slice(0, 500).map(p => `<option value="${esc(p)}">`).join("");
  if (!S.sel || !S.files.has(S.sel)) { const first = S.judged[0]?.anchors[0]?.path; if (first && S.files.has(first)) selectFile(first); else { $("#whyOut").innerHTML = `<p class="mute">Pick a file to see the decisions that govern it.</p>`; $("#codeWrap").hidden = true; } }
  else selectFile(S.sel);
}
async function loadDemo(id) {
  const meta = S.demos.find(x => x.id === id) || S.demos[0];
  setBusy(`Loading the ${meta.title} demo…`);
  const d = await (await fetch(`demos/${meta.id}.json`)).json();
  S.files = new Map(Object.entries(d.files)); S.cache = new Map(); S.name = d.name; S.demo = true; S.sel = null; S.broken = false; S.breakage = d.breakage;
  document.querySelectorAll("#demos button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.id === meta.id)));
  S.label = `demo, ${meta.stack}`; resetRecord(); await buildGraph(); await refresh(S.label); setBusy("");
}
async function loadFolder(list) {
  const arr = [...list].filter(f => f.webkitRelativePath && !SKIP.test(f.webkitRelativePath)); if (!arr.length) return;
  setBusy(`Reading ${arr.length} files…`);
  const root = arr[0].webkitRelativePath.split("/")[0];
  S.files = new Map(arr.map(f => [f.webkitRelativePath.slice(root.length + 1), f])); S.cache = new Map(); S.name = root; S.demo = false; S.sel = null; S.broken = false; S.breakage = null;
  document.querySelectorAll("#demos button").forEach(b => b.setAttribute("aria-pressed", "false")); resetRecord();
  const notes = await buildGraph(); await refresh(notes ? "" : "no .because vault yet"); setBusy(""); show("check");
}
const BINARY = /\.(png|jpe?g|gif|webp|ico|bmp|pdf|zip|gz|tgz|bz2|7z|jar|war|class|exe|dll|so|dylib|bin|wasm|woff2?|ttf|otf|eot|mp[34]|mov|avi|webm|wav|ogg|psd|sketch|fig|parquet|pkl|pt|onnx|h5|db|sqlite)$/i;
function parseRepo(s) {
  const m = String(s).trim().replace(/\.git$/, "").replace(/^https?:\/\//, "").replace(/^github\.com\//, "")
    .match(/^([\w.-]+)\/([\w.-]+)(?:\/tree\/([^/]+)(?:\/(.+?))?)?\/?$/);
  return m && { owner: m[1], repo: m[2], ref: m[3] || "", sub: (m[4] || "").replace(/\/$/, "") };
}
async function gh(path) {
  let r;
  try { r = await fetch(`https://api.github.com${path}`, { headers: { Accept: "application/vnd.github+json" } }); }
  catch { throw new Error("couldn't reach GitHub from this page. In a sandboxed preview, use “Open a folder on this computer” instead; on the hosted site, check your connection."); }
  if (r.status === 404) throw new Error("repository not found. It may be private: for private code, clone it and use “Open a folder on this computer”.");
  if (r.status === 403 || r.status === 429) {
    const reset = +r.headers.get("x-ratelimit-reset"); const mins = reset ? Math.max(1, Math.round((reset * 1000 - Date.now()) / 60000)) : null;
    throw new Error(`GitHub's limit for anonymous requests was reached${mins ? `; try again in about ${mins} min` : ""}, or open a local clone instead.`);
  }
  if (!r.ok) throw new Error(`GitHub answered ${r.status}.`);
  return r.json();
}
async function loadGitHub(input) {
  const spec = parseRepo(input);
  if (!spec) { $("#status").textContent = "Paste a repository like github.com/owner/repo or owner/repo."; return; }
  const { owner, repo, sub } = spec; let ref = spec.ref;
  setBusy(`Fetching ${owner}/${repo} from GitHub…`);
  try {
    if (!ref) ref = (await gh(`/repos/${owner}/${repo}`)).default_branch;
    const tree = await gh(`/repos/${owner}/${repo}/git/trees/${encodeURIComponent(ref)}?recursive=1`);
    const pre = sub ? sub + "/" : "", files = new Map();
    for (const t of tree.tree || []) {
      if (t.type !== "blob" || (pre && !t.path.startsWith(pre))) continue;
      const rel = t.path.slice(pre.length);
      if (SKIP.test(rel) || BINARY.test(rel) || t.size > 1.5e6 || /(^|\/)\.relate\//.test(rel)) continue;
      files.set(rel, { url: `https://raw.githubusercontent.com/${owner}/${repo}/${encodeURIComponent(ref)}/${t.path.split("/").map(encodeURIComponent).join("/")}`, size: t.size });
      if (files.size >= 6000) break;
    }
    if (!files.size) throw new Error(sub ? `nothing found under ${sub}/ on ${ref}.` : "the repository has no readable text files.");
    S.files = files; S.cache = new Map(); S.name = `${owner}/${repo}${sub ? "/" + sub : ""}`; S.demo = false; S.sel = null; S.broken = false; S.breakage = null;
    S.label = `GitHub, ${ref}${tree.truncated || files.size >= 6000 ? ", large repo: first 6,000 files" : ""}`;
    document.querySelectorAll("#demos button").forEach(b => b.setAttribute("aria-pressed", "false")); resetRecord();
    const notes = await buildGraph(); await refresh(notes ? S.label : S.label + ", no .because vault yet"); setBusy(""); show("check");
    try { const u = new URL(location.href); u.searchParams.set("repo", S.name); history.replaceState(null, "", u); } catch {}
  } catch (e) { setBusy(""); $("#status").textContent = `Couldn't import ${owner}/${repo}: ${e.message}`; }
}
function setBusy(m) { $("#busy").textContent = m; $("#busy").hidden = !m; }
function show(tab) {
  document.querySelectorAll("[role=tab]").forEach(t => t.setAttribute("aria-selected", String(t.dataset.tab === tab)));
  document.querySelectorAll("[role=tabpanel]").forEach(p => p.hidden = p.id !== "p-" + tab);
  if (tab === "graph") requestAnimationFrame(renderGraph);
}

// ---------------------------------------------------------------- wiring
document.querySelectorAll("[role=tab]").forEach(t => t.addEventListener("click", () => show(t.dataset.tab)));
$("#tabs").addEventListener("keydown", e => { const tabs = [...document.querySelectorAll("[role=tab]")], i = tabs.indexOf(document.activeElement); if (i < 0) return; const n = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (n) { const t = tabs[(i + n + tabs.length) % tabs.length]; t.focus(); show(t.dataset.tab); } });
S.demos = [];
$("#folder").addEventListener("change", e => loadFolder(e.target.files).catch(err => { setBusy(""); $("#status").textContent = "Couldn't read that folder: " + err.message; }));
$("#recheck").addEventListener("click", async () => { await refresh(); });
function download(name, type, body) { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([body], { type })); a.download = name; document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500); }
$("#exportJson").addEventListener("click", () => {
  const nodes = (S.all || []).map(d => ({ id: d.id, title: d.title, state: d.state, status: S.judged.find(x => x.id === d.id)?.status || d.state, kind: d.kind, severity: d.severity, anchors: d.anchors }));
  const edges = (S.all || []).flatMap(d => [...(d.depends_on || []).map(t => ({ from: d.id, to: t, type: "DEPENDS_ON" })), ...(d.replaced || []).map(r => ({ from: d.id, to: r.id, type: "SUPERSEDES" }))]);
  download(`${(S.name || "because").replace(/[^\w.-]+/g, "-")}-decisions.json`, "application/json", JSON.stringify({ repository: S.name, exported: new Date().toISOString(), nodes, edges }, null, 2));
});
$("#exportSvg").addEventListener("click", () => {
  const svg = $("#graph").cloneNode(true); svg.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  const cs = getComputedStyle(document.documentElement); svg.setAttribute("style", `font-family:sans-serif;background:${cs.getPropertyValue("--bg") || "#fff"}`);
  download(`${(S.name || "because").replace(/[^\w.-]+/g, "-")}-graph.svg`, "image/svg+xml", new XMLSerializer().serializeToString(svg));
});
try { if (!localStorage.getItem("because.onboarded")) $("#onboard").hidden = false; } catch { $("#onboard").hidden = false; }
$("#onboardClose").addEventListener("click", () => { $("#onboard").hidden = true; try { localStorage.setItem("because.onboarded", "1"); } catch {} });
$("#dfind").addEventListener("input", e => { (S.filter ||= { status: "ALL", text: "" }).text = e.target.value; renderCheck(); });
$("#statusChips").addEventListener("click", e => { const b = e.target.closest("[data-status]"); if (!b) return; (S.filter ||= { status: "ALL", text: "" }).status = b.dataset.status; renderCheck(); });
$("#breakBtn").addEventListener("click", async () => {
  const b = S.breakage; if (!b) return; const t = await text(b.file);
  if (!S.broken) { S.orig = t; S.cache.set(b.file, b.edits.reduce((s, [x, y]) => s.replace(x, y), t)); }
  else S.cache.set(b.file, S.orig);
  S.broken = !S.broken; await refresh(S.broken ? `${b.file} edited in your browser` : S.label);
});
$("#ghForm").addEventListener("submit", e => { e.preventDefault(); loadGitHub($("#ghUrl").value); });
$("#fileFilter").addEventListener("input", renderFiles);
$("#code").addEventListener("input", () => { if (S.sel) S.cache.set(S.sel, $("#code").value); $("#codeNote").textContent = "Edited in your browser only. Press Re-check to see what your change breaks."; });
$("#recheck2").addEventListener("click", async () => { await refresh("re-checked your edits"); show("check"); });
$("#intentForm").addEventListener("submit", e => { e.preventDefault(); runIntent(); });
function renderChips() {
  const rej = q(`MATCH (d:Decision {state: 'active'})-[:REJECTED]->(a:Alternative) OPTIONAL MATCH (d)-[:ANCHORED_TO]->(p:Path)
                 WITH a, collect(p.path) AS paths RETURN a.text AS text, paths[0] AS path LIMIT 3`);
  const ex = [...rej.map(r => ({ intent: r.text, path: r.path || "", label: r.text.length > 34 ? r.text.slice(0, 33) + "…" : r.text })), { intent: "add a health check endpoint", path: "", label: "Add a health check" }];
  $("#intentChips").innerHTML = ex.map((e, i) => `<button class="btn" type="button" data-i="${i}">${esc(e.label)}</button>`).join("");
  $("#intentChips").querySelectorAll("button").forEach(b => b.addEventListener("click", () => { const e = ex[+b.dataset.i]; $("#intent").value = e.intent; $("#intentPath").value = e.path; runIntent(); }));
  $("#intentOut").innerHTML = `<p class="mute">The verdict appears here: clear, constrained, or reconsider.</p>`;
}
document.querySelectorAll("#recForm input, #recForm textarea, #recForm select").forEach(el => el.addEventListener("input", renderRecord));
document.querySelectorAll("[data-out]").forEach(b => b.addEventListener("click", () => { S.outTab = b.dataset.out; document.querySelectorAll("[data-out]").forEach(x => x.setAttribute("aria-pressed", String(x === b))); renderRecord(); }));
$("#rCopy").addEventListener("click", async () => { try { await navigator.clipboard.writeText($("#rOut").textContent); $("#rCopy").textContent = "Copied"; } catch { $("#rCopy").textContent = "Select and copy"; } setTimeout(() => $("#rCopy").textContent = "Copy", 1600); });
$("#qForm").addEventListener("submit", e => { e.preventDefault(); runQuery(); });
function renderQueryExamples() {
  const p = (q("MATCH (:Decision {state: 'active'})-[:ANCHORED_TO]->(p:Path) RETURN p.path AS path LIMIT 1")[0] || {}).path || "README.md";
  EXAMPLES["Decisions governing a file"] = `MATCH (d:Decision {state: 'active'})-[:ANCHORED_TO]->(p:Path)\nWHERE '${p.replace(/'/g, "")}' = p.path OR '${p.replace(/'/g, "")}' STARTS WITH p.path + '/'\nRETURN DISTINCT d.id AS id, d.title AS decision`;
  $("#qEx").value = "Decisions governing a file"; $("#cypher").value = EXAMPLES["Decisions governing a file"]; runQuery();
}
$("#qEx").innerHTML = Object.keys(EXAMPLES).map(k => `<option>${esc(k)}</option>`).join("");
$("#qEx").addEventListener("change", () => { $("#cypher").value = EXAMPLES[$("#qEx").value]; runQuery(); });
let lastW = 0; const ro = new ResizeObserver(() => { const w = $("#graph").parentElement.clientWidth; if (w !== lastW && !$("#p-graph").hidden) { lastW = w; renderGraph(); } }); ro.observe($("#graph").parentElement);
fetch("demos/index.json").then(r => r.json()).then(list => {
  S.demos = list;
  $("#demos").innerHTML = list.map(d => `<button class="btn" type="button" data-id="${esc(d.id)}" aria-pressed="false"><b>${esc(d.title)}</b><span>${esc(d.stack)}</span></button>`).join("");
  $("#demos").querySelectorAll("button").forEach(b => b.addEventListener("click", () => loadDemo(b.dataset.id).catch(err => { setBusy(""); $("#status").textContent = "Couldn't load that demo: " + err.message; })));
  let start = null; try { start = new URLSearchParams(location.search).get("repo"); } catch {}
  if (start) { $("#ghUrl").value = start; return engine().then(() => loadGitHub(start)); }
  return loadDemo(list[0].id);
}).catch(err => { setBusy(""); $("#status").textContent = "Couldn't start the engine: " + err.message; console.error(err); });
