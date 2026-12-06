# Example walkthrough: auditing the Helbing-Molnar model

This audits the [Helbing-Molnar social force model](https://github.com/comses-education/helbing-molnar-1995) at commit `75b0375`, step by step.
Run every command from the repo folder.
It assumes `make setup` has been run and `.env` holds your `ASU_RC_API_KEY`, as the [README's Setup section](README.md#setup) describes.

## 1. The release

Clone the model into `workspace/` and make a release of its commit in `releases/`:

```bash
git clone https://github.com/comses-education/helbing-molnar-1995 workspace/helbing-molnar-1995
git -C workspace/helbing-molnar-1995 checkout --quiet 75b0375
make release FROM=workspace/helbing-molnar-1995 EXCLUDE=omf-artifacts
RELEASE=helbing-molnar-1995-75b0375
```

If you have run this before, skip this step: the release is already in `releases/`.
`workspace/`, `releases/` and `runs/` are ignored by git, so nothing the walkthrough makes ends up in this repo's history.
`omf-artifacts/` holds reports from an earlier analysis of the model (a verification report, a model card and others), so it is left out of the release; the report names it as excluded.

## 2. The audit

```bash
make audit RELEASE=$RELEASE
```

It runs on the models and within the limits of [llm_config.toml](llm_config.toml).
On 2026-12-02 this audit took about two hours and 44 model calls; on 2026-12-06, 40 minutes and 47 calls, and later that day 80 minutes and 54 calls.
The audit runs on its own in the background, and the terminal follows it, one line per model call, checked file and finished session.
Ctrl-C stops following, not the audit.

## 3. While it runs, and after

```bash
make watch                    # follow it again
make stop                     # end it early: its agent sessions close and its containers are removed
less runs/latest/report.md    # the report, once the audit is done
```

`runs/latest` points to the newest run folder; its output is in the `.log` file next to it.

Three runs of this audit, from 2026-12-02 and 2026-12-06, are in [example_runs/](example_runs/), each with its log beside it.
Read the newest first, [helbing-molnar-1995-75b0375-20261206-070638](example_runs/helbing-molnar-1995-75b0375-20261206-070638/report.md): the older two predate fixes to their reports' spend and withheld files.
