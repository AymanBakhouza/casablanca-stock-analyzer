# Deployment and maintenance (Phase 5)

The site is a static frontend on GitHub Pages. It reads the JSON snapshots in `data/api/v1/`;
Flask is only a local development server and is never deployed.

> **Current state.** The workflow below is in the repository, but the live site
> (https://aymanbakhouza.github.io/casablanca-stock-analyzer) **still serves the old version**,
> published by the previous branch-based Pages setup, until the release in Step 5.5 is done:
> first switch the Pages source to GitHub Actions, then merge into `main` (see the checklist).
> Until then, nothing in this file describes what the live URL serves.

## 1. Pipeline

One workflow, `.github/workflows/ci.yml`, with three jobs:

```
test ──► build-site ──► deploy
```

| Job | Runs on | Does | Permissions |
|---|---|---|---|
| `test` | every push, pull request and manual run | installs with `constraints.txt`, `pip check`, full test suite (Node 24 required), snapshot check, data validation, rebuild from scratch, clean-tree check ([`DATA_PIPELINE.md`](DATA_PIPELINE.md)) | read the repository |
| `build-site` | every event, after `test` succeeds | `python scripts/build_site.py --out "$RUNNER_TEMP/site"`; uploads the Pages artifact **only** for a push or manual run on `main` | read the repository |
| `deploy` | **only** a push or manual run on `main`, and only after `test` and `build-site` succeed | publishes the artifact with `actions/deploy-pages` | `pages: write`, `id-token: write`, in this job only |

* The workflow default is `permissions: contents: read`; no other job gets more.
* Pull requests and other branches are tested and the site is built and verified, but never
  uploaded or deployed.
* `deploy` uses the concurrency group `pages` with `cancel-in-progress: false`: a deployment
  that has started always finishes, and a newer one replaces any still waiting. The `test`
  job has no concurrency limit, so pull requests never wait for deployments.
* Every action is pinned to a full commit SHA (section 5). Checkout never keeps the token
  (`persist-credentials: false`).
* Each job has a timeout (15 min for `test`, 10 min for the others).

## 2. What Pages publishes

`scripts/build_site.py` copies an explicit list of files into a new folder outside the
repository, then verifies it:

| Published | Files |
|---|---|
| Pages | `index.html`, `stock.html`, `compare.html`, `watchlist.html` |
| Styles | `css/*.css` |
| Scripts | `js/*.js` |
| Data | `data/api/v1/**/*.json` (meta, companies, summary, prices and metrics per ticker) |

That is 29 files today. The build fails if the output contains anything else (hidden files
and symlinks included), if a page's `src`/`href` or a page link inside a script points to a
file that is not published, if a local path in a page or script starts with `/` (it would
break under the project URL `/<repo>/`), if `js/api.js`
does not read the relative `data/api/v1/` path, or if a company lacks its prices or metrics.

**Not published by Pages:** `backend/` (including `casabourse.db`), `data/stocks.csv`,
`data/calendar/`, `scripts/`, `tests/`, `docs/`, `fetch_data.py`, `README.md`,
`README.es.md`, the requirements files, `constraints.txt`, `pytest.ini`, `.gitignore` and `.github/`.

**Not published is not the same as private.** The repository is public: every committed file,
the database and the CSV included, can be read and downloaded on GitHub. The build only keeps
them out of the website. Never commit secrets or personal data.

Chart.js (jsDelivr, pinned with an SRI hash) and the fonts (Google Fonts) are loaded from
external hosts; they are not part of the artifact.

## 3. Release and deployment checklist

**Before releasing**

- [ ] `python -m pytest` passes locally (with Node 24 for the frontend tests).
- [ ] `python scripts/export_static_api.py --check` reports the snapshots are up to date.
- [ ] `git status` is clean; the diff contains no `__pycache__`, stray `.db`/`.csv` files or
      backups (`backend/backups/` is git-ignored).
- [ ] The latest CI run of the branch is green.

**Releasing** (the person who owns the repository), in this order

- [ ] **First**, once only: **Settings → Pages → Build and deployment → Source: GitHub
      Actions.** Do this *before* merging. With the old branch source still active, a push to
      `main` would make the old setup publish the whole branch again, and the workflow's
      `deploy` job could not publish. The new version goes live with the first successful
      `deploy`; what the URL shows between the switch and that deployment is up to GitHub,
      so merge soon after switching.
- [ ] Optional but recommended: in **Settings → Environments → `github-pages`**, check the
      deployment branch rule. The workflow itself only deploys from `main`; an environment rule
      limited to `main` adds a second, server-side guard. Check what is configured:
      do not assume a rule exists.
- [ ] **Then** merge or push the reviewed branch to `main`. That push triggers the workflow:
      `test` → `build-site` → `deploy`, which publishes the site.
- [ ] If `main` was pushed before the switch, or `deploy` failed, start the workflow again on
      `main` after fixing the cause (Actions → CI → Run workflow, branch `main`).

**After deploying**

- [ ] The CI run on `main` is green for `test`, `build-site` and `deploy`.
- [ ] All four pages load at the live URL with their data and charts, and a stock page
      (`stock.html?ticker=IAM`) shows its data.
- [ ] Files that are no longer published return 404 on the live site, for example
      `/backend/casabourse.db`, `/data/stocks.csv` and `/scripts/db.py`.
- [ ] Pages caches files for about 10 minutes: an old page can mix with new files right after
      a release; reloading fixes it.

**Rolling back**

- **To make the rollback last:** commit it on `main` (`git revert` the faulty commit) and push;
  CI tests and deploys the result. This is the only rollback that persists.
- **Quick, temporary:** re-run an earlier successful run of the workflow on `main` (Actions →
  the run → Re-run all jobs); it rebuilds and deploys that run's commit. GitHub only allows
  re-running a run for a limited time after it first ran (30 days at the time of writing), and
  the rollback lasts only until the next deployment: any later push to `main` (or manual run)
  deploys the newer version again. Follow it with a rollback commit on `main`.

## 4. Updating `constraints.txt` safely

`requirements.txt` / `requirements-dev.txt` say *what* is installed; `constraints.txt` fixes
the exact version of every package, indirect dependencies included. Its header has the
step-by-step procedure; in short:

1. Create a **new, empty** Python 3.11 virtual environment (never reuse your working one).
2. Change the pins in the requirements files if needed.
3. `python -m pip install -r requirements-dev.txt` **without** `-c`, so new versions resolve.
4. `pip freeze > constraints.txt`, then restore the header (pip and setuptools stay excluded).
5. `python -m pip check`, `python -m pytest`, `python scripts/export_static_api.py --check`.
6. Commit the requirements and constraints files **together**, and let CI confirm.

`tests/test_phase5_ci.py` fails if a requirement is pinned to a different version than in
`constraints.txt`, if a line is not an exact `name==version` pin, or if pip/setuptools appear.
pandas stays on 2.2.x on purpose (see `requirements.txt`).

## 5. Updating the SHA-pinned GitHub Actions

Every `uses:` line names a full commit SHA followed by the release tag as a comment, for
example `actions/checkout@<40-hex SHA> # v7.0.1`. Tags can be moved; a SHA cannot.

| Action | Used in |
|---|---|
| `actions/checkout` | `test`, `build-site` |
| `actions/setup-python` | `test`, `build-site` |
| `actions/setup-node` | `test` |
| `actions/upload-pages-artifact` | `build-site` |
| `actions/deploy-pages` | `deploy` |

To update one:

1. Read the action's release notes for the new tag (breaking changes, runtime, inputs).
2. Resolve the tag to a commit:
   ```bash
   # example for actions/checkout v7.0.1: escape the dots and anchor the end,
   # so v7.0.1 does not also match v7.0.10
   git ls-remote --tags https://github.com/actions/checkout.git \
     | grep -E 'refs/tags/v7\.0\.1(\^\{\})?$'
   ```
   If a `refs/tags/vX.Y.Z^{}` line is listed (an annotated tag), use **its** SHA, which is the
   commit; otherwise use the SHA on the `refs/tags/vX.Y.Z` line.
3. Optionally inspect that exact commit: `git fetch --depth 1 <repo URL> <SHA>`, then
   `git show FETCH_HEAD:action.yml` (check `runs.using`, e.g. `node24`).
4. Replace the SHA **and** the `# vX.Y.Z` comment on **every** `uses:` line of that action
   (checkout and setup-python appear twice).
5. Update the expected pins in `tests/test_phase5_ci.py` (`PINNED_ACTIONS`); for
   `deploy-pages` also in `tests/test_phase5_pages.py` (`test_deploy_job_is_minimal`).
6. Run `python -m pytest`, push to a branch and check that CI is green before merging.

The tests fail if an action is not pinned to a 40-character SHA, if the comment does not
match the expected tag, or if an action outside the allowed list is used.
