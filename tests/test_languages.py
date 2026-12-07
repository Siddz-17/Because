"""Symbol resolution and code rules in every supported language."""
import pytest

from because import anchors, checks, lang

A = anchors.Anchor

PY = '''import sys


class Gateway:
    class Retry:
        def delay(self, n):
            return n * 2

    def charge(self, amount):
        return amount

    def charge(self, amount, currency):  # redefinition: both count
        return amount


if sys.version_info >= (3, 11):
    def helper():
        return 1
else:
    def helper():
        return 2

TTL = 24 * 3600
'''

JAVA = '''package pay;
class Gateway {
  int charge(int cents) { return cents; }
  int charge(String cents) { return Integer.parseInt(cents); }
  static class Retry { int delay(int n) { return n * 2; } }
}
'''

TS = '''export class Api {
  get(url: string) { return fetch(url); }
  static Inner = class { ping() { return 1; } };
}
export function formatDate(d: Date) { return d.toISOString(); }
export const TIMEOUT_MS = 8 * 1000;
'''

GO = '''package pay
type Gateway struct{}
func (g *Gateway) Charge(c int) int { return c }
func helper() int { return 1 }
const TTL = 24 * 3600
'''

RUST = '''pub struct Gateway;
impl Gateway { pub fn charge(&self, c: u32) -> u32 { c } }
mod retry { pub fn delay(n: u32) -> u32 { n * 2 } }
'''

FILES = {"src/gateway.py": PY, "src/Gateway.java": JAVA, "src/api.ts": TS, "src/pay.go": GO, "src/lib.rs": RUST}


@pytest.fixture
def code(tmp_path):
    for rel, text in FILES.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return tmp_path


@pytest.mark.parametrize("path,symbol", [
    ("src/gateway.py", "Gateway.Retry.delay"),          # nested class
    ("src/gateway.py", "Gateway.charge"),               # duplicate definitions
    ("src/gateway.py", "gateway.Gateway.charge"),       # module-qualified
    ("src/gateway.py", "helper"),                       # defined under if/else
    ("src/gateway.py", "TTL"),
    ("src/Gateway.java", "Gateway.charge"),             # both overloads
    ("src/Gateway.java", "Gateway.charge(String)"),     # one overload by signature
    ("src/Gateway.java", "Gateway.Retry.delay"),
    ("src/api.ts", "Api.get"), ("src/api.ts", "formatDate"), ("src/api.ts", "TIMEOUT_MS"),
    ("src/pay.go", "Gateway.Charge"), ("src/pay.go", "helper"),
    ("src/lib.rs", "Gateway.charge"), ("src/lib.rs", "retry.delay"),
])
def test_symbols_resolve(code, path, symbol):
    kind, h = anchors.fingerprint(code, A(path, symbol))
    assert kind == "symbol" and h, (path, symbol, kind)


def test_overloads_are_all_watched_and_one_can_be_singled_out(code):
    both = anchors.fingerprint(code, A("src/Gateway.java", "Gateway.charge"))
    one = anchors.fingerprint(code, A("src/Gateway.java", "Gateway.charge(int)"))
    p = code / "src/Gateway.java"
    p.write_text(p.read_text().replace("return Integer.parseInt(cents);", "return 0;"))
    anchors._CACHE.clear()
    assert anchors.fingerprint(code, A("src/Gateway.java", "Gateway.charge")) != both
    assert anchors.fingerprint(code, A("src/Gateway.java", "Gateway.charge(int)")) == one


def test_python_duplicates_are_all_watched(code):
    before = anchors.fingerprint(code, A("src/gateway.py", "helper"))
    p = code / "src/gateway.py"
    p.write_text(p.read_text().replace("return 2", "return 3"))  # the else-branch definition
    anchors._CACHE.clear()
    assert anchors.fingerprint(code, A("src/gateway.py", "helper")) != before


@pytest.mark.parametrize("path,broken", [("src/gateway.py", "def broken(:\n"), ("src/api.ts", "function (\n"),
                                         ("src/pay.go", "func {\n"), ("src/lib.rs", "fn (\n"),
                                         ("src/Gateway.java", "class {\n")])
def test_parse_errors_are_reported_not_mistaken_for_deletion(code, path, broken):
    (code / path).write_text(FILES[path] + broken)
    assert anchors.fingerprint(code, A(path))[0] == "unparseable"


@pytest.mark.parametrize("check,ok", [
    ("value: TTL == 86400 in src/gateway.py", True),
    ("value: TTL == 86400 in src/pay.go", True),
    ("value: TIMEOUT_MS == 8000 in src/api.ts", True),
    ("value: TIMEOUT_MS < 5000 in src/api.ts", False),
    ("calls: fetch in src/api.ts", True),
    ("never-calls: fetch in src/api.ts", False),
    ("calls: Integer.parseInt in src/Gateway.java", True),
    ("never-calls: eval in src/**/*", True),
])
def test_code_rules_across_languages(code, check, ok):
    assert checks.run(code, check).ok is ok, checks.run(code, check)


def test_calls_ignore_comments_and_strings():
    found = lang.calls('// fetch("/a")\nconst s = "fetch(1)";\napi.fetch(2);\n', ".ts")
    assert [c[0] for c in found] == ["api.fetch"]
