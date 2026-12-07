"""Rebuild the decision vaults for the web-app (TypeScript) and infra (Terraform/Docker/K8s) demos.

    python scripts/seed_more_examples.py

Together with scripts/seed_example.py (payments-api, Python) these show that because.
works on any stack: anchors and checks are about files and text, not one language.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ["BECAUSE_STABLE_IDS"] = "1"

from because import model, vault  # noqa: E402
from because.model import NewDecision as D  # noqa: E402


def web_app() -> None:
    root = REPO / "examples" / "web-app"
    shutil.rmtree(root / ".because", ignore_errors=True)
    vault.init(root)
    rec = lambda d, **kw: model.record(root, d, **kw)["id"]  # noqa: E731

    redux = rec(D(
        title="Redux Toolkit holds global state",
        topics=["state"], choice="One Redux store with slices for orders and session.",
        rationale="The team knew Redux and the devtools are good.",
        anchors=["src/state"], source="initial setup"))

    storage = rec(D(
        title="Only lib/storage.ts touches localStorage",
        kind="constraint", severity="hard", topics=["storage", "reliability"],
        context="Safari private mode throws on localStorage writes; a crash on checkout came from a component writing directly.",
        choice="Components and state read and write through load() and save() in src/lib/storage.ts, which catch failures and version keys.",
        rationale="One place to handle unavailable storage and to migrate key shapes between releases.",
        rejected=[{"text": "read and write localStorage directly in components",
                   "reason": "an uncaught Safari private-mode exception broke checkout"},
                  {"text": "IndexedDB for everything", "reason": "async API for tiny values; more code than the problem needs"}],
        anchors=["src/lib/storage.ts"],
        checks=[r"absent: localStorage\. in src/components/**/*", r"absent: localStorage\. in src/state/**/*",
                r"present: localStorage in src/lib/storage.ts"],
        source="incident WEB-31"))

    api = rec(D(
        title="All HTTP goes through lib/api.ts",
        kind="constraint", severity="hard", topics=["http"],
        choice="Components and stores call api(); nothing else calls fetch().",
        rationale="Auth header, an 8s timeout and error shape live in one place instead of being copied into every call.",
        rejected=[{"text": "call fetch directly in components", "reason": "each call forgot the timeout or the auth header"},
                  {"text": "axios", "reason": "an extra dependency for what fetch and AbortController already do"}],
        anchors=["src/lib/api.ts"],
        checks=[r"never-calls: fetch in src/components/**/*.tsx", r"present: AbortController in src/lib/api.ts"],
        depends_on=[storage], source="PR #18"))

    rec(D(
        title="Global state lives in one Zustand store",
        kind="decision", severity="soft", topics=["state"],
        choice="Zustand stores in src/state; no Redux.",
        rationale="Redux boilerplate slowed a four-person team; Zustand gives the same selectors in a fraction of the code.",
        rejected=[{"text": "Redux Toolkit", "reason": "too much ceremony for four people and a dozen screens"},
                  {"text": "React Context for all global state", "reason": "every update re-rendered the whole order list"}],
        anchors=["src/state/store.ts"],
        checks=[r"absent: from ['\"](redux|@reduxjs/toolkit)['\"] in src/**/*", r"present: zustand in src/state/store.ts"],
        depends_on=[api], source="RFC-4"), supersedes=redux,
        supersede_reason="Redux boilerplate slowed the team; Zustand covers the same needs")

    dates = rec(D(
        title="Dates are UTC ISO strings, formatted only by formatDate",
        kind="convention", severity="hard", topics=["dates", "i18n"],
        choice="APIs and state carry ISO 8601 UTC strings; only src/lib/dates.ts turns them into text, with Intl.DateTimeFormat.",
        rationale="Mixed Date objects and local strings caused off-by-one-day bugs for users west of UTC.",
        rejected=[{"text": "moment.js", "reason": "67 KB for formatting the browser already does"},
                  {"text": "format dates with toLocaleString in components", "reason": "inconsistent formats and timezone bugs"}],
        anchors=["src/lib/dates.ts"],
        checks=[r"absent: toLocaleString\( in src/components/**/*", r"present: Intl\.DateTimeFormat in src/lib/dates.ts"],
        source="bug WEB-12"))

    rec(D(
        title="Feature flags come from the flags endpoint",
        severity="soft", topics=["release"],
        choice="src/flags.ts holds defaults and loads overrides with api('/flags').",
        rationale="Product can flip features without a deploy; defaults keep the app working offline.",
        rejected=[{"text": "build-time environment variables for flags", "reason": "every flag change needed a release"}],
        anchors=["src/flags.ts"], checks=[r"present: export const flags in src/flags.ts"],
        depends_on=[api], source="PR #22"))

    rec(D(
        title="Styling is Tailwind only",
        kind="convention", severity="soft", topics=["styling"],
        choice="Utility classes with Tailwind; no CSS-in-JS.",
        rationale="No runtime styling cost and one design vocabulary across the app.",
        rejected=[{"text": "styled-components", "reason": "runtime cost and a flash of unstyled content on first load"}],
        anchors=["tailwind.config.js"],
        checks=[r"absent: styled-components|@emotion in src/**/*", r"absent: styled-components in package.json"],
        depends_on=[dates], source="design review"))
    print("seeded", root / ".because")


def infra() -> None:
    root = REPO / "examples" / "infra"
    shutil.rmtree(root / ".because", ignore_errors=True)
    vault.init(root)
    rec = lambda d, **kw: model.record(root, d, **kw)["id"]  # noqa: E731

    jenkins = rec(D(
        title="Deploy from the self-hosted Jenkins server",
        topics=["deploy"], choice="A Jenkins job builds and deploys on every merge.",
        rationale="It was already running for another team.", anchors=[".github/workflows"], source="2023 setup"))

    pin = rec(D(
        title="Base images are pinned by digest",
        kind="constraint", severity="hard", topics=["docker", "supply-chain"],
        context="Twice a rebuilt :latest image changed system libraries under us and broke prod with no code change.",
        choice="Every FROM line names an image by @sha256 digest; Renovate proposes digest bumps as PRs.",
        rationale="The same bytes run in CI, staging and prod, and every base-image change is reviewed.",
        rejected=[{"text": "use the latest tag for base images", "reason": "unreproducible builds broke prod twice"},
                  {"text": "pin by version tag only", "reason": "tags can be re-pushed; digests cannot"}],
        anchors=["Dockerfile"],
        checks=[r"absent: ^FROM\s+\S+:latest in **/Dockerfile*", r"present: @sha256: in Dockerfile"],
        source="incident OPS-7"))

    deploy = rec(D(
        title="Deploys run only from main, through GitHub Actions with OIDC",
        kind="constraint", severity="hard", topics=["deploy", "security"],
        choice="The deploy workflow triggers on main only and assumes an AWS role through OIDC; no AWS keys exist anywhere.",
        rationale="Short-lived credentials cannot leak from CI settings, and deploys are tied to reviewed commits.",
        rejected=[{"text": "long-lived AWS access keys stored as CI secrets", "reason": "a leaked key would give standing access to prod"},
                  {"text": "keep the Jenkins server", "reason": "one person maintained it and it lagged on security patches"}],
        anchors=[".github/workflows/deploy.yml", "infra/iam.tf"],
        checks=[r"config: on.push.branches == [main] in .github/workflows/deploy.yml",
                r"config: permissions.id-token == write in .github/workflows/deploy.yml",
                r"absent: AWS_SECRET_ACCESS_KEY in .github/**/*.yml"],
        depends_on=[pin], source="RFC-11"), supersedes=jenkins,
        supersede_reason="Jenkins needed a maintainer we no longer had; OIDC removes stored keys")

    rec(D(
        title="Secrets come from AWS Secrets Manager",
        kind="constraint", severity="hard", topics=["security"],
        choice="Pods load secrets through a secretRef synced from Secrets Manager; nothing secret is committed.",
        rationale="Rotation happens in one place and no secret ever lands in git history.",
        rejected=[{"text": "commit a .env file for local and prod config", "reason": "secrets end up in git history forever"},
                  {"text": "Kubernetes secrets committed as base64 YAML", "reason": "base64 is encoding, not encryption"}],
        anchors=["k8s/deployment.yaml"],
        checks=["missing: .env", r"absent: (?i)password\s*[:=]\s*\S+ in k8s/*.yaml"],
        depends_on=[deploy], source="security review SEC-3"))

    buckets = rec(D(
        title="Every S3 bucket blocks public access",
        kind="constraint", severity="hard", topics=["security", "storage"],
        choice="Each aws_s3_bucket has a public access block with all four settings true.",
        rationale="A public bucket is the most common cloud data leak; making it structural beats reviewing ACLs.",
        rejected=[{"text": "review bucket ACLs case by case", "reason": "an audit found one bucket the review had missed"}],
        anchors=["infra/s3.tf"],
        checks=[r"present: block_public_acls\s*=\s*true in infra/*.tf", r"present: restrict_public_buckets\s*=\s*true in infra/*.tf"],
        source="audit 2025-Q4"))

    rec(D(
        title="Pods set CPU and memory limits",
        severity="soft", topics=["kubernetes", "reliability"],
        choice="Every container declares requests and limits.",
        rationale="One leaking pod used to starve its neighbours on the same node.",
        rejected=[{"text": "rely on namespace default limits", "reason": "defaults were too generous to protect neighbours"}],
        anchors=["k8s/deployment.yaml"], checks=[r"present: limits: in k8s/*.yaml"],
        depends_on=[pin], source="incident OPS-12"))
    _ = buckets
    print("seeded", root / ".because")


if __name__ == "__main__":
    web_app()
    infra()
