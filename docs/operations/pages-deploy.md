# GitHub Pages deploy — architecture & gotchas

How the live site gets deployed, and the failure modes that have already cost
debugging round-trips. Verified 2026-07-05.

## Deploy paths

- Pages source is **GitHub Actions** (repo Settings → Pages, since 2026-07-05).
  The only deploy pipeline is `.github/workflows/pages.yml` (push to main +
  `workflow_dispatch`). It stamps the `sw.js` CACHE_NAME with the short SHA
  before uploading, so a deploy from any other pipeline would ship an
  unstamped service worker.
- Before 2026-07-05 the source was "Deploy from a branch": GitHub's built-in
  Jekyll workflow ("pages build and deployment", `dynamic` event) ran on every
  push — bot pushes included — and raced `pages.yml`, deploying an unstamped,
  Jekyll-processed copy whenever it finished last. If checks named
  "pages build and deployment (dynamic)" ever reappear, the Pages source
  setting has regressed to branch mode.

## Valuation publication

The Pages workflow waits for a matching valuation manifest. If an assumption,
holding, policy, event, ticker or history change arrives before the full sync,
the deploy job skips that revision. The existing site remains live. The
analysis workflow dispatches a new deployment after validating and pushing
the complete set. Check `python3 -m scripts.analysis.valuation_snapshot --pages`
on the checkout to diagnose a deferral. The browser still enforces expiry.
Independent feed updates such as FX can deploy between valuation refreshes.

## Bot data commits need an explicit dispatch

The four data workflows (`daily-forex-update`, `twrr-refresh`,
`analysis-sync`, `update-vt-sectors`) push with `GITHUB_TOKEN` and a skip-ci
marker, so their pushes trigger **no** push workflows — the deploy included.
Each therefore ends with a "Trigger Pages deploy" step that runs
`gh workflow run pages.yml --ref main` (requires `actions: write`; the
`workflow_dispatch` API is exempt from the GITHUB_TOKEN no-retrigger rule),
gated on a commit actually having been pushed (`changes_detected` output, or
`pushed` in `twrr-refresh`). The commit-and-push step is inline shell in all
four, with a rebase-and-retry push loop: the scripts run for minutes, so
another bot push (dependabot auto-merge, another data job) can land mid-run
and a plain push dies non-fast-forward (update-vt-sectors, 2026-09-21). The
loop rebases onto the new tip and retries; after 3 failed attempts the step
fails loudly rather than silently dropping the update. Removing the deploy
step doesn't fail anything — it silently leaves the live site's data stale
until the next human push.

## Gotchas that already bit

- **The CSP lives in two places that are BOTH enforced.** Every main page has a
  `<meta http-equiv="Content-Security-Policy">` tag, and `_headers` repeats the
  same policy as an HTTP header. The browser intersects them, so loosening one
  copy leaves the other's restriction live — e.g. allowing `blob:` in the meta
  tags but not in `_headers` still blocks blob URLs on the deployed site (this
  silently killed the liquid-glass refraction lens when its displacement map
  moved from `data:` to `blob:` URLs; the only symptom is a console CSP
  warning). Update every copy together; `tests/python/test_csp_consistency.py`
  fails on drift. (`data/output/figures/twrr.html` intentionally has no meta copy.)

- **A skip-ci marker anywhere in the head commit message** — body included,
  even quoted in prose — makes GitHub skip ALL push workflows, deploy
  included, with no error anywhere. The `.husky/commit-msg` hook now blocks
  it in local commits (`ALLOW_SKIP_CI=1 git commit ...` to bypass
  intentionally; runner-side bot commits are unaffected because husky isn't
  installed there).
- **Re-running only the failed deploy job** fails with `Multiple artifacts
named "github-pages"` — every attempt uploads another artifact into the
  same run. Re-run _all_ jobs, or just push again.
- **Concurrent pages runs race at activation, not at checkout.** The
  concurrency group cancels an older in-flight run when a newer one starts,
  but a run whose `deploy-pages` step has already fired still activates its
  deployment — and Pages activates whichever deployment COMPLETES last, not
  the newest commit (2026-10-07: a push-triggered deploy of a code-only commit
  completed after the TWRR-dispatched deploy of the data commit pushed 6s
  later, so the live site served the pre-data-commit content; both runs
  showed green). Symptom: the deployed files are one commit behind `main`
  right after a green deploy. Fix: re-dispatch `pages.yml` once the race
  settles; verify with `curl` against the live file, not the run status.
- "Deployment failed, try again later." (annotation on the deploy job) is a
  generic GitHub-backend rejection, not a repo problem — it hit both the
  legacy and Actions pipelines repeatedly in early July 2026 with a 33 MB
  artifact and all systems green on githubstatus. `pages.yml` now retries the
  deploy step once automatically; if both attempts fail, re-dispatch before
  digging.

## Cloudflare Worker deploy (`worker/src/index.js`)

- `pages.yml` deploys only the static frontend. Edits to `worker/src/index.js`
  deploy via `.github/workflows/deploy-worker.yml` (on `main` pushes touching
  `worker/**`, plus `workflow_dispatch`; requires `CLOUDFLARE_API_TOKEN` and
  `CLOUDFLARE_ACCOUNT_ID` repository secrets) or manually via `make deploy-worker`
  (`cd worker && npx --yes wrangler deploy`).
- For manual deploys, check Wrangler CLI auth non-interactively first:
  `cd worker && npx wrangler whoami`. Running `wrangler deploy` without a CLI
  token opens an interactive browser OAuth callback on `localhost:8976` and
  blocks until approved (signing into `dash.cloudflare.com` separately does not
  authorize Wrangler CLI).
- Verify the live deploy with
  `curl -sS -i "https://api.lyeutsaon.com/prices?symbols=VT,ANET,GOOG,PDD"`
  (expect `HTTP/2 200` and all held tickers).

## Workflow conventions (match these when editing/adding workflows)

- Action pins: `actions/checkout@v7`, `actions/setup-node@v7`,
  `actions/setup-python@v7`, `actions/github-script@v9` (verified 2026-08-27;
  every workflow uses these majors — don't introduce a different one).
- Runtimes: Node 24, Python 3.12 (`ci.yml` carries them as env vars; a few
  data workflows pin `'3.x'` instead — that drift is tolerated there).

## Debugging Actions without `gh` auth

`gh` is typically unauthenticated on this machine; the repo is public, so
plain `curl` works (unauthenticated rate limit: 60 req/hr):

```bash
# Runs of one workflow / all runs for one commit
curl -s "https://api.github.com/repos/ryusoh/fund/actions/workflows/pages.yml/runs?per_page=15"
curl -s "https://api.github.com/repos/ryusoh/fund/actions/runs?head_sha=<full-sha>"

# Step-level results, then the actual failure text
curl -s "https://api.github.com/repos/ryusoh/fund/actions/runs/<run-id>/jobs"
curl -s "https://api.github.com/repos/ryusoh/fund/check-runs/<job-id>/annotations"
```

The Pages settings endpoint (`/repos/ryusoh/fund/pages`) 404s without auth —
infer deploy behaviour from run history instead.

## Post-deployment evidence

After Pages deploys, `scripts/agents/deploy_check.py pages` compares the
stamped service worker and four live HTML entry points with the checkout
used for upload. The Worker workflow checks the public missing-symbols
response on `/prices` without requesting live market data. Both jobs retry
propagation five times with a 15-second interval. A mismatch fails the run.
Check for a superseding deployment before deciding to roll back or retry.
