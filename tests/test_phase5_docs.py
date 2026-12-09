"""Phase 5.4: the documentation matches what Phase 5 implemented.

Two kinds of assertion:

* Parsed from the source of truth, so changing the code or workflow without the docs fails:
  - backend/app.py (parsed with ast, not imported): DEFAULT_CORS_ORIGINS, DEFAULT_PORT, HOST
    and the FLASK_DEBUG true values (_TRUE);
  - scripts/build_site.py: the published pages, folder patterns and the file count;
  - .github/workflows/ci.yml: the Python and Node versions and the list of actions used.
* Fixed text, chosen on review (wording changes need the test updated too): the old-version
  notices, Flask being for local development only, "not published" vs "private", the release
  order (Pages source before merging into main), the rollback limits, the anchored tag grep,
  the unverified-environment-rule wording, the files listed as not published, the API contract
  sections and the CI rebuild description.
"""
from __future__ import annotations

import ast
import re

import pytest

import build_site
from conftest import ROOT

DOCS = ["README.md", "README.es.md", "docs/API_CONTRACT.md", "docs/DATA_PIPELINE.md",
        "docs/DEPLOYMENT.md"]
ENV_VARS = ["CASABOURSE_DB", "FLASK_DEBUG", "PORT", "CASABOURSE_CORS_ORIGINS"]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def app_constant(name: str):
    """A literal module-level constant of backend/app.py, without importing the app."""
    for node in ast.parse(read("backend/app.py")).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(name)


def ci_values(key: str) -> set[str]:
    """Every value of `key: "<value>"` in the workflow."""
    return set(re.findall(rf'^\s*{key}: "([^"]+)"$', read(".github/workflows/ci.yml"), re.M))


def flat(text: str) -> str:
    """Whitespace collapsed, so wrapped Markdown lines compare as one sentence."""
    return " ".join(text.split())


def quotes(text: str) -> list[str]:
    """Each Markdown blockquote (consecutive "> " lines) as one flattened string."""
    blocks = re.findall(r"(?:^>.*\n?)+", text, re.M)
    return [flat(re.sub(r"^> ?", "", b, flags=re.M)) for b in blocks]


def section(text: str, heading: str) -> str:
    """From a heading line (matched as a whole line) to the next heading of level 1 to 3."""
    start = re.search(rf"^{re.escape(heading)}$", text, re.M).start()
    nxt = re.search(r"^#{1,3} ", text[start + len(heading):], re.M)
    return text[start:start + len(heading) + nxt.start()] if nxt else text[start:]


# ── README (Phase 6.7: English README.md and Spanish README.es.md) ─────────

# Per language: the headings each test reads and the reviewed phrases it requires. The Spanish
# phrases are the ones approved in Phase 5; the English ones are their translations.
README = {
    "README.md": {
        "features": "## Features",
        "old_version": "still serves the old version",
        "order": ("first switch the GitHub Pages source", "then merge into `main`"),
        "requirements": "### Requirements",
        "env": "#### Environment variables",
        "debug_off": "off",
        "host_sentence": "The host is always `{host}`.",
        "flask": "### Local Flask API",
        "flask_only": "Flask is for local development only",
        "listens": "The server listens only on `{host}`",
        "deploy": "## Deployment",
        "not_private": ("does not mean *private*", "repository is public"),
        "tree": "## Project structure",
    },
    "README.es.md": {
        "features": "## Funcionalidades",
        "old_version": "todavía es la versión antigua",
        "order": ("primero cambiar el origen", "después fusionar en `main`"),
        "requirements": "### Requisitos",
        "env": "#### Variables de entorno",
        "debug_off": "desactivado",
        "host_sentence": "El host es siempre `{host}`.",
        "flask": "### API Flask local",
        "flask_only": "Flask es solo para desarrollo local",
        "listens": "El servidor escucha solo en `{host}`",
        "deploy": "## Despliegue",
        "not_private": ("no significa *privado*", "repositorio es público"),
        "tree": "## Estructura del proyecto",
    },
}
READMES = list(README)


@pytest.mark.parametrize("rel", READMES)
def test_readme_says_the_live_demo_is_still_the_old_version(rel):
    readme, w = read(rel), README[rel]
    (head,) = [q for q in quotes(readme) if w["old_version"] in q]
    assert readme.index(w["old_version"]) < readme.index(w["features"])
    assert "5.5" in head
    # release order: Pages source first, then the merge into main
    first, then = w["order"]
    assert head.index(first) < head.index(then)


@pytest.mark.parametrize("rel", READMES)
def test_readme_requirements_and_installation(rel):
    readme = read(rel)
    req = section(readme, README[rel]["requirements"])
    (python,), (node,) = ci_values("python-version"), ci_values("node-version")
    assert f"| Python | **{python}** |" in req and f"| Node.js | **{node}** |" in req
    assert f"python{python} -m venv" in readme
    assert "python -m pip install -r requirements-dev.txt -c constraints.txt" in readme
    assert "CASABOURSE_REQUIRE_NODE=1" in readme and "python -m pytest" in readme


@pytest.mark.parametrize("rel", READMES)
def test_readme_documents_every_environment_variable_with_its_real_default(rel):
    w = README[rel]
    env = section(read(rel), w["env"])
    rows = {m.group(1): m.group(2) for m in re.finditer(r"^\| `(\w+)` \| ([^|]+) \|", env, re.M)}
    assert sorted(rows) == sorted(ENV_VARS)
    assert ",".join(app_constant("DEFAULT_CORS_ORIGINS")) in rows["CASABOURSE_CORS_ORIGINS"]
    assert str(app_constant("DEFAULT_PORT")) in rows["PORT"]
    assert "backend/casabourse.db" in rows["CASABOURSE_DB"]
    assert w["debug_off"] in rows["FLASK_DEBUG"]
    for value in app_constant("_TRUE"):
        assert f"`{value}`" in env
    port_row = re.search(r"^\| `PORT` \|.*$", env, re.M).group(0)
    assert w["host_sentence"].format(host=app_constant("HOST")) in port_row


@pytest.mark.parametrize("rel", READMES)
def test_readme_says_flask_is_local_development_only(rel):
    readme, w = read(rel), README[rel]
    assert w["flask_only"] in readme
    notice = flat(section(readme, w["flask"]).split(w["env"])[0])
    assert w["listens"].format(host=app_constant("HOST")) in notice


@pytest.mark.parametrize("rel", READMES)
def test_readme_distinguishes_unpublished_from_private(rel):
    deploy = flat(section(read(rel), README[rel]["deploy"]))
    for phrase in README[rel]["not_private"]:
        assert phrase in deploy
    assert "docs/DEPLOYMENT.md" in deploy
    assert "regénéralas" not in read(rel)                              # typo fixed


@pytest.mark.parametrize("rel", READMES)
def test_readme_tree_lists_the_phase5_files(rel):
    tree = section(read(rel), README[rel]["tree"])
    for name in ("ci.yml", "build_site.py", "constraints.txt", "requirements.txt"):
        assert name in tree


# ── DEPLOYMENT.md ──────────────────────────────────────────────────────────

def test_deployment_says_the_live_site_is_still_old():
    doc = read("docs/DEPLOYMENT.md")
    (head,) = [q for q in quotes(doc) if "still serves the old version" in q]
    assert doc.index("still serves the old version") < doc.index("## 1. Pipeline")
    assert "5.5" in head
    assert head.index("switch the Pages source to GitHub Actions") < head.index("merge into `main`")


def test_deployment_lists_exactly_what_is_published():
    doc = read("docs/DEPLOYMENT.md")
    published = section(doc, "## 2. What Pages publishes")
    for page in build_site.PAGES:
        assert f"`{page}`" in published
    for folder, pattern in build_site.TREES:
        assert f"`{folder}/{pattern}`" in published
    assert f"{len(build_site.selected_files())} files today" in published


def test_deployment_names_what_is_not_published_and_that_the_repo_is_public():
    published = section(read("docs/DEPLOYMENT.md"), "## 2. What Pages publishes")
    for name in ("`backend/`", "`casabourse.db`", "`data/stocks.csv`", "`data/calendar/`",
                 "`scripts/`", "`tests/`", "`docs/`", "`.github/`", "`constraints.txt`",
                 "`.gitignore`", "`README.md`"):
        assert name in published, name
    assert "Not published is not the same as private" in published
    assert "repository is public" in published


def test_deployment_does_not_claim_an_unverified_environment_rule():
    doc = read("docs/DEPLOYMENT.md")
    assert "do not assume a rule exists" in doc
    assert not re.search(r"environment (only allows|restricts|is restricted)", doc)


def test_deployment_matches_the_workflow():
    doc, ci = read("docs/DEPLOYMENT.md"), read(".github/workflows/ci.yml")
    actions = sorted(set(re.findall(r"uses: (actions/[\w-]+)@", ci)))
    table = section(doc, "## 5. Updating the SHA-pinned GitHub Actions")
    assert sorted(set(re.findall(r"^\| `(actions/[\w-]+)` \|", table, re.M))) == actions
    for job in ("`test`", "`build-site`", "`deploy`"):
        assert job in section(doc, "## 1. Pipeline")
    assert "`pages: write`, `id-token: write`" in doc and "cancel-in-progress: false" in doc
    for text in ("git ls-remote --tags", "^{}", "PINNED_ACTIONS", "# vX.Y.Z"):
        assert text in table


def test_tag_grep_is_anchored_and_escaped():
    """The documented pattern matches v7.0.1 and its ^{} line, never v7.0.10 or v7x0x1."""
    table = section(read("docs/DEPLOYMENT.md"), "## 5. Updating the SHA-pinned GitHub Actions")
    (pattern,) = re.findall(r"grep -E '([^']+)'", table)
    lines = {"refs/tags/v7.0.1": True, "refs/tags/v7.0.1^{}": True, "refs/tags/v7.0.10": False,
             "refs/tags/v7.0.10^{}": False, "refs/tags/v7x0x1": False, "refs/tags/v7.0.1-rc": False}
    for line, expected in lines.items():
        assert bool(re.search(pattern, f"0123abc\t{line}")) is expected, line


def test_deployment_documents_constraints_update_and_checklist():
    doc = read("docs/DEPLOYMENT.md")
    constraints = section(doc, "## 4. Updating `constraints.txt` safely")
    for text in ("new, empty", "without", "pip freeze > constraints.txt", "together"):
        assert text in constraints
    checklist = section(doc, "## 3. Release and deployment checklist")
    assert "/backend/casabourse.db" in checklist and "/data/stocks.csv" in checklist


def test_release_order_switches_the_pages_source_before_merging():
    releasing = flat(section(read("docs/DEPLOYMENT.md"), "## 3. Release and deployment checklist")
                     .split("**Releasing**")[1].split("**After deploying**")[0])
    lower = releasing.lower()                       # "Merge" and "merge" both count
    switch = lower.index("source: github actions")
    merge = lower.index("merge or push the reviewed branch to `main`")
    assert switch < merge
    assert "*before* merging" in releasing
    assert "That push triggers the workflow" in releasing[merge:]


def test_rollback_explains_its_limits():
    rollback = flat(read("docs/DEPLOYMENT.md").split("**Rolling back**")[1].split("## 4.")[0])
    assert "git revert" in rollback and "only rollback that persists" in rollback
    assert "limited time" in rollback                                   # re-run window
    assert "any later push to `main`" in rollback                       # a newer deploy replaces it


# ── API_CONTRACT.md and DATA_PIPELINE.md ───────────────────────────────────

def test_api_contract_moves_phase5_items_to_implemented():
    contract = read("docs/API_CONTRACT.md")
    future = section(contract, "## 3. Remaining future items")
    rows = re.findall(r"^\| (?!Item|---)(.+?) \|", future, re.M)
    assert rows == ["Removing legacy endpoints (including `prediction_next`)"]
    status = contract[:contract.index("\n---\n")]
    assert "Phase 5" in status and "tests/test_phase5_config.py" in status
    rows = re.findall(r"^\| (§\d)", status, re.M)
    assert rows == sorted(rows)                                          # table in section order
    flask = section(contract, "### Flask configuration (Phase 5, local development only)")
    for text in ("PORT", "FLASK_DEBUG", "CASABOURSE_CORS_ORIGINS", "`/api/*`"):
        assert text in flask
    assert f"Always `{app_constant('HOST')}`" in flask
    assert "legacy endpoints" in flat(flask) and "§2" in flask          # scope: v1 and legacy
    assert contract.index("### Flask configuration") < contract.index("## 2. Legacy endpoints")
    assert "same-origin `GET`/`HEAD`" in flask and "browsers do send `Origin`" in flask
    assert "cumulative_price_return_pct" in contract and "1.2" in contract   # Phase 4 terms kept


def test_data_pipeline_documents_the_ci_rebuild():
    ci_section = section(read("docs/DATA_PIPELINE.md"), "## Continuous integration (Phase 5)")
    for text in ("$RUNNER_TEMP", "byte-identical", "never hard-coded", "data_generated_on",
                 "--no-backup", "export_static_api.py --check --db"):
        assert text in ci_section
    assert "AV-2024-035" in read("docs/DATA_PIPELINE.md")                   # Phase 2 terms kept


# ── All edited documents ───────────────────────────────────────────────────

@pytest.mark.parametrize("rel", DOCS)
def test_relative_links_resolve(rel):
    base = (ROOT / rel).parent
    for target in re.findall(r"\]\(([^)#]+)\)", read(rel)):
        if not re.match(r"[a-z]+://", target):
            assert (base / target).exists(), (rel, target)


@pytest.mark.parametrize("rel", DOCS)
def test_no_forecast_or_live_data_claims(rel):
    text = read(rel)
    if rel != "docs/API_CONTRACT.md":            # the contract documents the deprecated legacy field
        assert not re.search(r"predic", text, re.IGNORECASE)
    assert not re.search(r"tiempo real|mercado abierto|real[- ]time", text, re.IGNORECASE)
