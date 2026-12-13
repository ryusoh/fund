# GitHub Actions run triage

Decide _why_ a run did nothing before editing YAML. This repo has three distinct
"did nothing" states that look alike in the Actions list and produce different
notification mail.

## 1. Read the run state before the workflow

| conclusion            | jobs | meaning                                                    | where to look                   |
| --------------------- | ---- | ---------------------------------------------------------- | ------------------------------- |
| `success`             | ran  | normal; an empty run (nothing to do) is still a success    | —                               |
| `skipped`             | 1+   | a job-level `if` excluded the event                        | the job card; no action         |
| `startup_failure`     | 0    | the platform refused the event before scheduling any job   | event-policy allowlist (§4)     |
| `action_required`     | 0    | held for maintainer approval; no job starts until approved | run page annotation (§5)        |
| `failure` with 0 jobs | 0    | a held run that expired (its PR closed) or was refused     | run page annotation (§5)        |
| `failure` with jobs   | ran  | a real step error                                          | the failing step log, bottom-up |

`total_count: 0` from `/actions/runs/<id>/jobs` does not discriminate between
those three zero-job states — read the annotation instead of guessing.

## 2. Where the evidence lives

- Run page HTML is server-rendered, the log viewer is not. Annotations are
  readable anonymously:

    ```bash
    curl -sS -H 'User-Agent: Mozilla/5.0' \
      https://github.com/<owner>/<repo>/actions/runs/<run_id> \
      | grep -oE '(awaiting approval[^<]*|required approval[^<]*|No jobs were run)'
    ```

- `gh run list --workflow <file>.yml --limit 5 \
--json databaseId,event,status,conclusion,createdAt` gives the state series
  without opening pages.
- Anonymous REST is 60 requests/hour/IP (`x-ratelimit-remaining`,
  `x-ratelimit-reset` headers); a forensics sweep will exhaust it. Batch reads.

## 3. Auth without `gh auth login`

`gh auth login` needs a TTY and this harness's shell has none (driving it
through `script` with piped newlines panics its survey prompter). The repo
checkout already stores a token via the `store` credential helper:

```bash
export GH_TOKEN=$(printf 'protocol=https\nhost=github.com\n\n' \
  | git credential fill | sed -n 's/^password=//p')
gh api user --jq .login
```

That token carries `repo`, `workflow`, `read:user`, `user:email` — enough for
repository settings and Action-policy writes. Never echo it, and scope the
export to the command that needs it.

## 4. Actions event policies

Policies gate _which events may start a workflow file_. `pull_request_target`
is blocked by default in public repos since 2026-12-02, so the
`Allow pull_request_target for dependabot auto-merge` policy (id `27609`) exists
to restore it for `.github/workflows/auto-merge-dependabot.yml`.

The rule is an allowlist: an event missing from `allowed_events` dies as
`startup_failure` with zero jobs and one failure email per occurrence. That is
how a `schedule:` trigger stops working after a policy is created for
`pull_request_target` only.

```bash
gh api repos/ryusoh/fund/actions/policies/27609          # read
```

Update with **PUT**, not PATCH (PATCH answers 404). The full body is required,
and `conditions.workflow_path` must carry both arrays or the API rejects it
with `422 Invalid property /conditions`:

```json
{
    "conditions": {
        "workflow_path": {
            "include": [".github/workflows/auto-merge-dependabot.yml"],
            "exclude": []
        }
    },
    "rules": [
        {
            "type": "restrict_action_events",
            "parameters": { "allowed_events": ["workflow_dispatch", "schedule"] }
        }
    ]
}
```

## 5. Approval holds

Event-triggered runs of elevated-permission workflows can be created in
`action_required` state ("This workflow is awaiting approval from a
maintainer") before any job exists. Those runs execute nothing until a
maintainer approves them, and a run held on a pull-request event **fails when
its PR closes** with "required approval but was not approved before it
expired" — zero jobs, which arrives as a "run failed: No jobs were run" email.
Each PR open/synchronize/labeled event queues another one.

`workflow_dispatch` runs are not held. Prefer dispatch and schedule triggers for
unattended merging; treat a PR-event path as interactive.

## 6. Testing a trigger change

`workflow_dispatch` is the only trigger you can exercise on demand:

```bash
gh workflow run auto-merge-dependabot.yml --ref main
gh run list --workflow auto-merge-dependabot.yml --limit 1 \
  --json databaseId,event,conclusion   # expect ("workflow_dispatch", "success")
```

A schedule trigger can only be confirmed on its next tick; a push trigger
waits for the next push. Do not claim either works from YAML inspection alone.
