# Security, error-handling, and dead-code pitfalls

Repo-specific lessons carried over from the retired Sentinel and Janitor
personas (see `docs/research/jules-retirement-plan.md`). The personas themselves remain
in Git history at `034e6c55`.

## Attack surface

This is not a typical web app: no SQL, no auth or session layer, no user
accounts. Concentrate on:

- **Cloudflare worker (`worker/src/index.js`)** — CORS origin validation,
  security headers on every response and the `OPTIONS` preflight, outbound
  `fetch` timeouts (`AbortSignal.timeout`), and length/element limits on query
  params.
- **Python pipeline (`scripts/`)** — secret scrubbing in logs and exceptions,
  safe temp directories, no `except: pass`, no shell or path injection from
  external data.
- **Frontend (`js/`)** — unsafe DOM sinks (`innerHTML`), secure randomness in
  financial contexts, empty or silent `catch` blocks.

## Pitfalls

- **Worker CORS:** parse `Origin` with the `URL` constructor, match `hostname`
  exactly, and enforce `https:`. `endsWith('.example.com')` on the raw string is
  bypassable via `…example.com.evil.com`.
- **Scrubbing secrets from logs:** replace every encoding of the key — raw,
  `urllib.parse.quote`, and `quote_plus` in Python; raw, `encodeURIComponent`,
  and `+`-form-encoding in JS. Use `scripts/utils/security_utils.py:scrub_secrets`
  rather than inline replacements.
- **Temp directories:** `tempfile.mkdtemp` needs explicit cleanup (`atexit` +
  `shutil.rmtree(..., ignore_errors=True)`); prefer `TemporaryDirectory` when
  the scope allows.
- **Financial RNG:** use `crypto.getRandomValues()`; never fall back to
  `Math.random()` — throw and fail closed.
- **Header parity:** keep security headers consistent between the static site
  (`_headers`) and worker responses; the weaker surface is the weak link.
- **Bandit `# nosec` comments:** keep `# nosec Bxxx` standalone at the end of a
  line and put the rationale on the preceding comment line (`bandit` parses
  trailing words after `# nosec` as test IDs and emits `Test in comment`
  warnings).

## Removing dead code

- Search with `git grep -n <target>` across **all** tracked files before
  deleting — including `.md`, `.sh`, `.yml`, `Makefile`, `.agents/`, `.js`,
  `.py`, `.css`, `.html`. A symbol, function, or script referenced by docs,
  skill workflows, shell scripts, or CI configs is not dead.
- Re-exported public API, worker entry points, CLI `main()`/`argparse` functions,
  and scripts referenced by skills or `bin/` wrappers are not dead just because
  tests or docs are the only in-repo caller.
- Never delete standalone scripts, CLI utilities, test fixtures, or gate helpers
  because they look unused.
- A symbol referenced only by its own test is still a dead-code candidate. When
  deleting production code, delete its tests in the **same commit**: the bot-PR
  hygiene gate allows test shrinkage only alongside production deletions.
- Commented-out blocks and unreachable application branches are also cleanup
  candidates after the reference search proves them unused.
- Ignore `js/vendor/**` and other third-party code, and never touch generated
  `data/`.

## TODOs and test integrity

- A TODO is actionable only when it names a concrete, currently true gap. If
  resolving it changes behavior, cover that behavior with a test; leave it when
  a safe, small change is not possible.
- Never satisfy a count-based gate with placeholder assertions or by restoring
  gutted versions of deleted tests. If a gate blocks legitimate work, stop and
  report the blockage instead of manufacturing coverage.
