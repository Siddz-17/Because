// Offline text embeddings for the in-browser search, the same recipe as because/embed.py:
// signed feature hashing over normalised words, word pairs and character trigrams.
export const DIM = 1024;
const STOP = new Set(`a an the and or but of to in on at for from by with without into onto over under
is are was were be been being it its this that these those we our us you your they them their
i me my do does did done use using used should would could can will just than then so such as
not no nor very also all any each every some via per vs before after while when where which
who what how why add adding make making new`.split(/\s+/));
const SYN = {one:"1",two:"2",three:"3",sec:"second",secs:"second",s:"second",ms:"millisecond",
  db:"database",postgresql:"postgres",mongo:"mongodb",sync:"synchronous",synchronously:"synchronous",
  async:"asynchronous",asynchronously:"asynchronous",retrying:"retry",retries:"retry",retried:"retry",
  immediate:"immediately",caching:"cache",cached:"cache",logging:"log",logger:"log",logs:"log",
  auth:"authentication",authn:"authentication",k8s:"kubernetes",env:"environment",config:"configuration",
  deps:"dependency",dependencies:"dependency",req:"request",resp:"response"};
const SUF = ["ations","ation","ingly","ing","edly","ed","ies","es","ly","s"];
const stem = w => { for (const s of SUF) if (w.length > s.length + 3 && w.endsWith(s)) return w.slice(0, -s.length) + (s === "ies" ? "y" : ""); return w; };
export function tokens(text) {
  text = String(text).toLowerCase().replace(/(\d+)\s*(s|sec|secs|ms)\b/g, "$1 $2");
  const out = [];
  for (let w of text.match(/[a-z0-9]+/g) || []) { w = SYN[w] || w; if (!STOP.has(w)) out.push(stem(w)); }
  return out;
}
function fnv(str, seed) { let h = seed >>> 0; for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; } return h >>> 0; }
export function embed(text) {
  const v = new Array(DIM).fill(0), words = tokens(text);
  const add = (f, w) => { const a = fnv(f, 2166136261), b = fnv(f, 3735928559); v[a % DIM] += (b & 1 ? 1 : -1) * w; };
  for (const w of words) add("w:" + w, 1);
  for (let i = 0; i + 1 < words.length; i++) add("b:" + words[i] + "_" + words[i + 1], 0.6);
  for (const w of words) { const p = `#${w}#`; for (let i = 0; i + 3 <= p.length; i++) add("c:" + p.slice(i, i + 3), 0.15); }
  const n = Math.hypot(...v) || 1;
  return v.map(x => x / n);
}
