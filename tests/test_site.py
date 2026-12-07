"""The website, in a real headless browser: demos load and verify, a bad commit is caught,
filters work, and a GitHub import (with GitHub's API mocked) builds and checks the vault."""
import functools
import http.server
import json
import threading
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
SITE = Path(__file__).resolve().parent.parent / "site"
REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def server():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    handler.log_message = lambda *a: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


@pytest.fixture(scope="module")
def page(server):
    with pw.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # noqa: BLE001
            pytest.skip(f"no browser available: {e}")
        pg = browser.new_page(viewport={"width": 1200, "height": 900})
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        yield pg
        browser.close()


@pytest.mark.parametrize("demo,total", [("payments-api", 9), ("web-app", 6), ("infra", 5)])
def test_demo_verifies_then_catches_bad_commit(page, server, demo, total):
    page.goto(server)
    page.click(f"#demos [data-id='{demo}']")
    page.wait_for_function(f"document.querySelector('#sum').innerText.includes('{total}/{total}')", timeout=30000)
    page.click("#breakBtn")
    page.wait_for_function("document.querySelector('#sum').innerText.includes('violated')", timeout=15000)
    page.click("#statusChips [data-status=VIOLATED]")
    assert page.locator("#checkList .dcard").count() >= 1
    page.click("#breakBtn")
    assert not page.errors, page.errors


def _vault_files(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and "/.relate/" not in "/" + rel and not rel.endswith(("index.md", "log.md")) and "__pycache__" not in rel:
            out[rel] = p.read_text(errors="replace")
    return out


def test_github_import_with_mocked_api(page, server):
    files = _vault_files(REPO / "examples" / "infra")
    tree = {"tree": [{"type": "blob", "path": k, "size": len(v)} for k, v in files.items()], "truncated": False}

    def api(route):
        url = route.request.url
        if url.endswith("/repos/acme/infra"):
            return route.fulfill(json={"default_branch": "main"})
        if "/git/trees/" in url:
            return route.fulfill(json=tree)
        return route.fulfill(status=404, body="{}")

    def raw(route):
        from urllib.parse import unquote
        rel = unquote(route.request.url.split("/acme/infra/main/", 1)[1])
        return route.fulfill(body=files.get(rel, ""), status=200 if rel in files else 404)

    page.route("https://api.github.com/**", api)
    page.route("https://raw.githubusercontent.com/**", raw)
    page.goto(server)
    page.fill("#ghUrl", "github.com/acme/infra")
    page.click("#ghForm button")
    page.wait_for_function("document.querySelector('#sum').innerText.includes('5/5')", timeout=30000)
    assert "acme/infra" in page.inner_text("#status")
    page.fill("#ghUrl", "github.com/acme/missing")
    page.click("#ghForm button")
    page.wait_for_function("document.querySelector('#status').innerText.includes('not found')", timeout=15000)
    assert not page.errors, page.errors


def test_rules_engine_matches_cli_on_code_rules(page, server):
    page.goto(server)
    page.wait_for_function("window.Rules !== undefined")
    res = page.evaluate("""() => {
      const f = [{path: 'a.ts', text: '// fetch(x)\\nconst s = "fetch(1)";\\napi.get(2)\\nexport const TIMEOUT_MS = 8 * 1000;'}];
      return [Rules.run('never-calls: fetch in a.ts', f).ok, Rules.run('value: TIMEOUT_MS == 8000 in a.ts', f).ok,
              Rules.run('calls: api.get in a.ts', f).ok, Rules.run('value: TIMEOUT_MS < 10 in a.ts', f).ok];
    }""")
    assert res == [True, True, True, False]


def test_export_and_onboarding(page, server):
    page.goto(server)
    page.evaluate("localStorage.clear()")
    page.reload()
    page.wait_for_function("document.querySelectorAll('#checkList .dcard').length > 0", timeout=30000)
    assert page.is_visible("#onboard")
    page.click("[data-tab=graph]")
    with page.expect_download() as d:
        page.click("#exportJson")
    data = json.loads(Path(d.value.path()).read_text())
    assert data["nodes"] and any(e["type"] == "DEPENDS_ON" for e in data["edges"])
