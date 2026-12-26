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

## 7. Scheduled pipeline repair

The [failure watcher](../../.github/workflows/pipeline-failure-alert.yml)
posts critical failures to the rolling monitor. A failed job can stop
before it writes an alert snapshot. The
[Codex coordinator](../../.agents/skills/pipeline-repair/SKILL.md)
therefore reads Actions directly, independently of the issue and the
research inbox. The watcher keeps its existing permissions.

Run `python3 -m scripts.agents.pipeline_repair` on trusted main with
GitHub CLI access to Actions and PR metadata. This read-only command
prints one JSON line for each watched workflow. It checks the latest
20 main runs per workflow, orders by run number and binds failed jobs to
the exact attempt and head. Exit 2 means some evidence is unavailable.
Always review the action field, even on exit 0.

| Observation                                                       | Coordinator decision                                                                                                                                                                              |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Newer run in progress                                             | Wait for completion.                                                                                                                                                                              |
| TWRR evening cron fails                                           | Wait through the 05:12 UTC Tuesday–Saturday safety net plus two hours for scheduling delays. The safety-net failure itself goes straight to triage. Manual refreshes can change provider results. |
| Current failure with a failed step                                | Check the last success, trusted main, logs and existing work. Reproduce a repository defect in isolation before proposing a tested PR.                                                            |
| Failure with no step, timeouts, approval holds or missing history | Inspect annotations, expected cadence and access. Escalate unresolved gaps privately.                                                                                                             |
| Newer success or successful retry                                 | Verify the expected output and its coverage. A green no-op may leave a gap.                                                                                                                       |

The first failed run since the last success names the repair branch.
Consecutive failures and retries reuse it. A matching PR in any state
blocks a second proposal. The coordinator also checks unrelated branch
names for overlapping work. If the failure streak fills the window,
inspect older history before selecting a repair. Keep a private record
of outstanding incidents across polls. The command has no durable state
and cannot prove that a cron fired on time.

For example, [analysis sync #295](https://github.com/ryusoh/fund/actions/runs/51935798313)
failed at the commit step. [PR #991](https://github.com/ryusoh/fund/pull/991)
corrected the push target. The next [run #296](https://github.com/ryusoh/fund/actions/runs/51936771529)
completed and [published the data](https://github.com/ryusoh/fund/commit/b98e7a928b012731ab42bae6e32c20882dd250e7).
That sequence calls for checking the publication and closing the private
incident. The rolling issue stays open.

**Suggested Codex Cloud schedule.** Start with one hourly read-only
coordinator, including weekends. Review its private handoffs before
authorizing PR creation. Configure recurrence separately in Codex.
The following task text can be used for the PR phase.

> Run the repository pipeline-repair skill on trusted main. Inspect all
> six workflows and reconcile prior incidents. You may open one tested
> repair PR for a reproduced repository defect. Report other findings
> privately. Leave merging, reruns, deployment and data recovery to
> separately authorized workflows.
