"""The chain, top to bottom: find claims, investigate them, assemble the record, ask for the points
to raise, write the report, and seal the run folder."""

import signal
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from model_audit.common import (
    AGENT_FOLDER,
    CONFIG_FILE,
    FIND_CLAIMS_FOLDER,
    PID_FILE,
    POINTS_FOLDER,
    PROMPTS,
    digest,
    manifest,
    now,
    write_json,
)
from model_audit.config import Config, Step
from model_audit.find_claims import find_claims
from model_audit.gateway import Budget
from model_audit.investigate import Brief, investigate
from model_audit.pi import (
    Context,
    Conversation,
    Opener,
    Outcome,
    Settings,
    finish,
    write_agent_files,
)
from model_audit.points import points
from model_audit.progress import write_pid
from model_audit.quotes import shown
from model_audit.record import AssemblyError, assemble, spend
from model_audit.report import render_report


def made_by(config: Config, pi_version: str) -> str:
    def on(step: Step) -> str:
        return f"{step.model} at {step.reasoning} reasoning"

    steps = config.steps
    return (
        f"pi {pi_version} with read, grep, find, ls and write, in a chain of checked steps: "
        f"claims found by {on(steps.find_claims)}, each claim checked by {on(steps.check_claim)}, "
        f"issues for the authors drafted by {on(steps.issues_for_authors)}"
    )


def run_json(context: Context, release: Path, withheld: list[str]) -> dict:
    return {
        "started": now(),
        "pi_version": context.settings.pi_version,
        "pi_image": context.settings.pi_image,
        "forwarder_image": context.settings.forwarder_image,
        "config_sha256": digest(context.run / CONFIG_FILE),
        "agent_files": manifest(context.run / AGENT_FOLDER),
        "prompts": manifest(PROMPTS),
        "release": str(release.resolve()),
        "bundle_files": manifest(context.files.inputs),
        "withheld_for_agents": withheld,
    }


@contextmanager
def stoppable(budget: Budget) -> Iterator[None]:
    """On SIGTERM, as `model-audit stop` sends it, or Ctrl-C: refuse every further model call and
    cut those under way, so each step ends at its next check and the run is still sealed.

    The signal handler only sets a flag; a thread does the cutting, so no signal interrupts a
    session while it closes its containers.
    """
    finished = threading.Event()

    def cut() -> None:
        while not finished.wait(0.25):
            if budget.stopped is not None:
                budget.cut()

    threading.Thread(target=cut, daemon=True).start()
    signals = (signal.SIGTERM, signal.SIGINT)
    main = threading.current_thread() is threading.main_thread()
    previous = (
        [signal.signal(each, lambda *_: budget.stop("stopped")) for each in signals] if main else []
    )
    try:
        yield
    finally:
        finished.set()
        for each, handler in zip(signals, previous, strict=False):
            signal.signal(each, handler)


def audit(release: Path, run: Path, settings: Settings, *, opener: Opener = Conversation) -> dict:
    """Run a whole audit into the new folder `run`; return what `result.json` holds."""
    config = settings.config
    run.mkdir(parents=True, exist_ok=False)
    write_pid(run / PID_FILE)
    try:
        (run / CONFIG_FILE).write_bytes(config.text.encode())
        write_agent_files(run / AGENT_FOLDER, config)
        files, withheld = shown(release, run)
        context = Context(run, files, settings, Budget(config.audit.limits), opener)
        write_json(run / "run.json", run_json(context, release, withheld))
        with stoppable(context.budget):
            result = chain(context)
        if context.budget.stopped is not None:
            result["stopped"] = True
        result["audit_calls"] = context.budget.calls
        result["ended"] = now()
        write_json(run / "result.json", result)
    finally:
        (run / PID_FILE).unlink(missing_ok=True)
    write_json(run / "manifest.json", manifest(run))
    return result


def chain(context: Context) -> dict:
    """Every step after the setup; what result.json says about them."""
    run, settings = context.run, context.settings
    try:
        found = find_claims(context)
    except Exception as error:
        found = Outcome(reason=f"driver error: {type(error).__name__}: {error}")
    finish(run / FIND_CLAIMS_FOLDER, found)
    result: dict = {"find_claims": found.reason or "accepted", "claims": {}}
    if found.value is not None:
        purpose, candidates, selection = found.value
        by_id = {claim.claim_id: claim for claim in candidates.claims}
        briefs = [Brief(by_id[item.claim_id], item, purpose) for item in selection.selected_claims]
        if briefs:
            with ThreadPoolExecutor(max_workers=len(briefs)) as pool:
                outcomes = list(pool.map(lambda brief: investigate(context, brief), briefs))
            result["claims"] = {
                brief.claim.claim_id: outcome.reason or "accepted"
                for brief, outcome in zip(briefs, outcomes, strict=True)
            }
    try:
        record, repairs = assemble(run, made_by(settings.config, settings.pi_version))
        try:
            record, result["points"] = points(record, run / POINTS_FOLDER, settings, context.budget)
        except Exception as error:  # the record is still written, with the reason
            reason = f"driver error: {type(error).__name__}: {error}"
            record = record.model_copy(update={"points_reason": reason})
            result["points"] = {"accepted": False, "reason": reason}
        record = record.model_copy(update={"spend": spend(run)})
        write_json(run / "audit.json", record)
        (run / "report.md").write_text(render_report(record), encoding="utf-8")
    except AssemblyError as error:
        result["record"] = {"written": False, "error": str(error)}
    except Exception as error:  # whatever went wrong, the run still gets its result.json
        result["record"] = {
            "written": False,
            "error": f"driver error: {type(error).__name__}: {error}",
        }
    else:
        result["record"] = {
            "written": True,
            "claims": {claim.claim_id: claim.status or claim.reason for claim in record.claims},
            "repairs": repairs,
        }
    return result
