# CLAUDE.md

model-audit audits a published computational model: pi agents in locked-down containers find the model's claims and check them against its code and saved results, and a report is written from the checked files.
Read [README.md](README.md) for what it does and how to run it; this file holds what a session working on the code needs beyond that.

## Commands

- `make test`: ruff, the format check, pyright and every test, including the ones that start containers (it sets `MODEL_AUDIT_PI_IMAGE` and `MODEL_AUDIT_FORWARDER_IMAGE` itself).
- `uv run pytest`: the quick tests only; tests that start containers are skipped.
- `make setup` rebuilds pi's image; run it after changing anything in `image/`.
- Run `make test` before every commit, and say so when a change was verified only with the quick tests.

## Decisions that belong to the owner

Ask before changing any of these, even when the change looks small:

- Limits of any kind (calls, minutes, timeouts, sizes) and the models in `llm_config.toml`; never add a constant that acts as a limit without asking.
- The prompts in `src/model_audit/prompts/`: they decide how the agent behaves, and their hashes go into every run.
- How evidence is judged: which files count as documentation, code or data (`capture/snapshot.py`, `Files.context_only` in `quotes.py`).
  Prose inside a code file counts as code, and `.txt` results outside a `data` folder count as documentation, by the owner's choice.
- The run folder's layout and the `make` interface: few targets, at most one required variable each, defaults derived rather than typed.

When a plan was agreed, build it as agreed; raise a real problem with it in one line instead of offering alternatives.

## How the code fits together

- [audit.py](src/model_audit/audit.py) runs the chain; [README.md](README.md) has a table of every module.
- Every agent session is a `pi.Conversation`: its own proxy (`gateway.Proxy`) on a Unix socket, a socat forwarder container, and pi's container, driven over pi's RPC mode.
  One `gateway.Budget` counts the calls and time of the whole audit across all proxies.
- `containers.check_pi` refuses any container whose settings differ from what `pi_args` asked for; change the two together.
- pi's `models.json` and `settings.json` are written per run from `llm_config.toml` into `<run>/agent/`; never hand-write them.
- After the audit starts, everything is read from the run folder only (`bundle/`, `release/`, the session folders), never from the release folder.
- Stopping: signal handlers only set `budget.stopped`; a thread cuts the calls under way.
  Never raise from a signal handler, so that no session is interrupted while it removes its containers.
- The proxy keeps its own reference to each upstream socket, because `http.client` drops the connection's socket once a reply that closes the connection begins.

## Tests

- [tests/fake_asu.py](tests/fake_asu.py) stands in for ASU's gateway; it serves the reasoning level a request asks for unless a reply sets another.
- [tests/configs.py](tests/configs.py) builds variants of `llm_config.toml`; [tests/toy.py](tests/toy.py) holds a tiny release, valid files of each kind pi writes, and `run_folder`.
- A test that starts a process and waits for it must wait for something the process itself writes (as the audit writes `audit.pid`), not for `Popen` to return.

## Runs and example runs

- A live audit spends the owner's ASU quota and takes 40 minutes to two hours; ask before starting one.
  ASU served about 5 to 10 tokens per second in December 2026, and models can be without capacity for hours.
- `example_runs/` holds sealed runs: every file is hashed in their `manifest.json`, so never edit a file inside them.
  Add a run by copying its folder and its `.log` whole, and stage it with `git add -f`, since the release's own `.gitignore` sits inside `bundle/`.

## Git

- Commit messages are short: a subject and a few lines at most.
- Push only when the owner asks.
