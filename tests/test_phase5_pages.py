"""Phase 5.3: GitHub Pages deployment.

* scripts/build_site.py publishes only the approved frontend files and verifies them;
* every local path resolves under a GitHub Pages project URL (/<repo>/), not only at a root;
* the workflow deploys only for a push or manual run on main, only after CI and the site
  build succeed, with elevated permissions only inside the deploy job.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pytest

import build_site
from build_site import BuildError
from conftest import ROOT, TICKERS

CI = ROOT / ".github" / "workflows" / "ci.yml"
PAGES = ["index.html", "stock.html", "compare.html", "watchlist.html"]
PROJECT_URL = "https://example.github.io/casablanca-stock-analyzer/"
MAIN_ONLY = ("github.ref == 'refs/heads/main' && "
             "(github.event_name == 'push' || github.event_name == 'workflow_dispatch')")


def expected_files() -> list[str]:
    """The approved set, from git (tracked files only), independent of build_site's globs."""
    tracked = subprocess.run(["git", "ls-files", "css", "js", "data/api/v1"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
    allowed = [f for f in tracked if re.fullmatch(r"css/[^/]+\.css|js/[^/]+\.js|data/api/v1/.+\.json", f)]
    return sorted(PAGES + allowed)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("pages") / "site"
    files = build_site.build(out)
    return out, files


@pytest.fixture
def built(tmp_path):
    """A fresh, verified copy of the site that a test may tamper with."""
    out = tmp_path / "site"
    build_site.build(out)
    return out


# ── The artifact contains only the approved frontend files ────────────────

def test_site_is_exactly_the_approved_files(site):
    out, files = site
    on_disk = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert files == on_disk == expected_files()
    assert len(files) == 4 + 2 + 6 + 3 + 2 * len(TICKERS)   # pages, css, js, json documents


def test_site_files_are_identical_to_the_repository(site):
    out, files = site
    for rel in files:
        assert (out / rel).read_bytes() == (ROOT / rel).read_bytes(), rel


def test_nothing_private_is_published(site):
    out, files = site
    for rel in files:
        assert not rel.startswith(("backend/", "tests/", "docs/", "scripts/", ".github/", "data/calendar/"))
        assert Path(rel).suffix in (".html", ".css", ".js", ".json"), rel
        assert not any(part.startswith(".") for part in Path(rel).parts), rel
    assert not (out / "data" / "stocks.csv").exists()
    assert not list(out.rglob("*.db")) and not list(out.rglob("*.py"))


# ── Paths work under a project URL ─────────────────────────────────────────

def test_page_references_resolve_under_a_project_url(site):
    """Resolve every local src/href the way a browser does at /<repo>/<page>."""
    out, files = site
    for page in PAGES:
        page_url = urljoin(PROJECT_URL, page)
        refs = build_site.local_refs((out / page).read_text(encoding="utf-8"))
        assert refs, page
        for ref in refs:
            url = urljoin(page_url, ref)
            assert url.startswith(PROJECT_URL), (page, ref, url)
            assert urlsplit(url).path[len(urlsplit(PROJECT_URL).path):] in files, (page, ref)


def test_data_and_js_links_resolve_under_a_project_url(site):
    out, files = site
    api = (out / "js" / "api.js").read_text(encoding="utf-8")
    assert "`data/api/v1/${path}.json`" in api                    # relative to the page
    documents = ["meta", "companies", "summary"] + [f"{kind}/{t}" for kind in ("prices", "metrics")
                                                   for t in TICKERS]
    for page in PAGES:
        for doc in documents:
            url = urljoin(urljoin(PROJECT_URL, page), f"data/api/v1/{doc}.json")
            assert url.startswith(PROJECT_URL)
            assert url[len(PROJECT_URL):] in files, url
    for rel in (f for f in files if f.endswith(".js")):
        text = (out / rel).read_text(encoding="utf-8")
        for target in re.findall(r"""href=["'`]([^"'`$?]+)""", text):
            assert urljoin(PROJECT_URL, target)[len(PROJECT_URL):] in files, (rel, target)


# ── Verification catches mistakes ──────────────────────────────────────────

@pytest.mark.parametrize("extra", ["backend/casabourse.db", "data/stocks.csv", "docs/README.md",
                                   "tests/test_x.py", ".nojekyll", "css/.hidden.css", "js/app.py",
                                   "data/calendar/holidays.json", "notes.txt"])
def test_verify_rejects_unapproved_files(built, extra):
    (built / extra).parent.mkdir(parents=True, exist_ok=True)
    (built / extra).write_text("x", encoding="utf-8")
    with pytest.raises(BuildError, match="not an approved frontend file"):
        build_site.verify(built)


def test_verify_rejects_symlinks(built):
    (built / "js" / "link.js").symlink_to(built / "js" / "api.js")
    with pytest.raises(BuildError, match="symlink"):
        build_site.verify(built)


@pytest.mark.parametrize("old,new,message", [
    ('href="css/style.css"', 'href="/css/style.css"', "root-absolute reference"),
    ('src="js/api.js"', 'src="/casablanca-stock-analyzer/js/api.js"', "root-absolute reference"),
    ('href="css/style.css"', 'href="css/missing.css"', "not published"),
    ('href="compare.html"', 'href="about.html"', "not published"),
])
def test_verify_rejects_broken_page_references(built, old, new, message):
    page = built / "index.html"
    html = page.read_text(encoding="utf-8")
    assert old in html
    page.write_text(html.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(BuildError, match=message):
        build_site.verify(built)


@pytest.mark.parametrize("snippet,message", [
    ("fetch('/data/api/v1/meta.json');", "root-absolute path"),
    ("location.href = `/stock.html`;", "root-absolute path"),
    ("const a = '<a href=\"about.html\">';", "page that is not published"),
])
def test_verify_rejects_broken_js_paths(built, snippet, message):
    js = built / "js" / "main.js"
    js.write_text(js.read_text(encoding="utf-8") + "\n" + snippet + "\n", encoding="utf-8")
    with pytest.raises(BuildError, match=message):
        build_site.verify(built)


def test_verify_rejects_a_non_relative_api_base(built):
    api = built / "js" / "api.js"
    api.write_text(api.read_text(encoding="utf-8").replace("`data/api/v1/${path}.json`",
                                                           "`https://cdn.example/${path}.json`"),
                   encoding="utf-8")
    with pytest.raises(BuildError, match="relative data/api/v1/ path"):
        build_site.verify(built)


@pytest.mark.parametrize("missing", ["data/api/v1/prices/ATW.json", "data/api/v1/metrics/TQM.json",
                                     "data/api/v1/meta.json", "watchlist.html", "js/api.js"])
def test_verify_rejects_missing_files(built, missing):
    (built / missing).unlink()
    with pytest.raises(BuildError, match="missing"):
        build_site.verify(built)


# ── Output directory rules ─────────────────────────────────────────────────

def test_refuses_an_output_inside_the_repository():
    target = ROOT / "_site_phase5_test"
    with pytest.raises(BuildError, match="outside the repository"):
        build_site.build(target)
    assert not target.exists()


def test_refuses_a_non_empty_output(tmp_path):
    (tmp_path / "keep.txt").write_text("user file", encoding="utf-8")
    with pytest.raises(BuildError, match="must not exist or must be an empty"):
        build_site.build(tmp_path)
    assert [p.name for p in tmp_path.iterdir()] == ["keep.txt"]


def test_refuses_an_output_that_is_a_file(tmp_path):
    target = tmp_path / "site"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(BuildError):
        build_site.build(target)


def test_allowlist_refuses_hidden_and_symlinked_sources(tmp_path):
    fake = tmp_path / "repo"
    for rel in expected_files():
        (fake / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, fake / rel)
    build_site.selected_files(fake)                                # the copy itself is fine
    (fake / "css" / ".hidden.css").write_text("", encoding="utf-8")
    with pytest.raises(BuildError, match="hidden"):
        build_site.selected_files(fake)
    (fake / "css" / ".hidden.css").unlink()
    (fake / "js" / "link.js").symlink_to(ROOT / "js" / "api.js")
    with pytest.raises(BuildError, match="symlink"):
        build_site.selected_files(fake)


def test_cli(tmp_path):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    ok = subprocess.run([sys.executable, "scripts/build_site.py", "--out", str(tmp_path / "site")],
                        cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert ok.returncode == 0, ok.stderr
    assert f"Site OK: {len(expected_files())} files" in ok.stdout
    bad = subprocess.run([sys.executable, "scripts/build_site.py", "--out", str(ROOT / "_site_cli_test")],
                         cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert bad.returncode == 1 and "outside the repository" in bad.stderr
    assert not (ROOT / "_site_cli_test").exists()


# ── Workflow wiring ────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def jobs():
    ci = CI.read_text(encoding="utf-8")
    body = ci[ci.index("\njobs:\n") + len("\njobs:\n"):]
    parts = re.split(r"^  ([\w-]+):\n", body, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def test_job_chain(jobs):
    assert list(jobs) == ["test", "build-site", "deploy"]
    assert "needs:" not in jobs["test"]
    assert re.search(r"^    needs: test$", jobs["build-site"], re.M)
    assert re.search(r"^    needs: \[test, build-site\]$", jobs["deploy"], re.M)


def test_deploy_only_for_push_or_manual_run_on_main(jobs):
    deploy_ifs = re.findall(r"^    if: (.+)$", jobs["deploy"], re.M)
    assert deploy_ifs == [MAIN_ONLY]
    # A job-level `if:` without a status function implies success() of every needed job.
    for job in jobs.values():
        assert "always()" not in job and "failure()" not in job and "continue-on-error" not in job
    assert "pull_request" not in jobs["deploy"]


def test_artifact_is_uploaded_only_on_main_from_the_verified_site(jobs):
    build = jobs["build-site"]
    assert build.index('python scripts/build_site.py --out "$RUNNER_TEMP/site"') < build.index(
        "actions/upload-pages-artifact@")
    upload = build[build.index("- name: Upload the Pages artifact"):]
    assert f"if: {MAIN_ONLY}" in upload
    assert "path: ${{ runner.temp }}/site" in upload
    assert "include-hidden-files" not in upload                  # default: hidden files excluded


def test_elevated_permissions_only_in_deploy(jobs):
    deploy = jobs["deploy"]
    perms = deploy[deploy.index("    permissions:\n"):]
    perms = re.findall(r"^      ([\w-]+): (\w+)$", perms.split("\n    environment:")[0], re.M)
    assert perms == [("pages", "write"), ("id-token", "write")]
    assert "permissions:" not in jobs["test"] and "permissions:" not in jobs["build-site"]


def test_deploy_job_is_minimal(jobs):
    deploy = jobs["deploy"]
    assert re.findall(r"uses: (\S+)", deploy) == [
        "actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346"]
    assert "run:" not in deploy and "checkout" not in deploy
    assert "name: github-pages" in deploy and "url: ${{ steps.deployment.outputs.page_url }}" in deploy
    assert "timeout-minutes:" in deploy


def test_deploy_concurrency_never_cancels_and_pull_requests_never_wait(jobs):
    assert "    concurrency:\n      group: pages\n      cancel-in-progress: false\n" in jobs["deploy"]
    assert "concurrency" not in jobs["test"] and "concurrency" not in jobs["build-site"]
    assert "\nconcurrency:" not in CI.read_text(encoding="utf-8")   # no workflow-wide limit


def test_build_site_job(jobs):
    build = jobs["build-site"]
    assert "persist-credentials: false" in build and 'python-version: "3.11"' in build
    assert "timeout-minutes:" in build and 'PYTHONDONTWRITEBYTECODE: "1"' in build
