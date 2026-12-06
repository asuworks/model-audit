# model-audit

model-audit uses ASU Research Computing's LLM gateway to generate a claim-assessment report from the documentation and code of a published computational model, doing the groundwork that helps a human reviewer carry out the review.
It finds the claims the documentation makes and checks the central ones against the code and the saved results.
The report says what holds, what does not, and which issues to raise with the authors, each backed by exact quotes from the release.

The main technical challenge model-audit attempts to solve is how to generate such claim-assessment reports for models with large documentation or codebases using open-weight models (short context) hosted on slow inference servers.

## How an audit works

```mermaid
%%{init: {"theme": "base", "look": "classic", "themeVariables": {"useGradient": false, "primaryColor": "#eef2ea", "primaryBorderColor": "#7a9471", "primaryTextColor": "#2f3a2c", "lineColor": "#6b7f62", "clusterBkg": "#f6f8f4", "clusterBorder": "#9caf88", "edgeLabelBackground": "#f6f8f4"}}}%%
flowchart TD
    R(["1. prepared release"]) --> F
    subgraph F["2. find the claims: one agent session"]
        direction LR
        P["purpose.toml"] --> C["candidates.toml"] --> S["selection.toml"]
    end
    F --> K["3. check each claim<br/>one agent session per claim, in parallel"]
    K --> A["4. audit.json<br/>built by code"]
    A --> I["5. issues for the authors<br/>one model call"]
    I --> O(["6. report.md"])
```

1. **Prepare the release** from CoMSES, a git commit or a folder.
   Web pages and PDFs become plain text; files written for AI coding assistants, such as `AGENTS.md`, are withheld.
2. **Find the claims:** the model's purpose and objectives, up to 8 candidate claims, and the at most 5 most central ones.
3. **Check each claim** against the code and saved results, finding for each statement and condition: holds, does not hold, cannot tell, or misstated.
4. **Build the record:** code gives each claim a status: apparent support, apparent conflict, insufficient evidence, or misstated by extraction.
5. **Draft the issues for the authors:** points to raise and open questions about method, each resting on evidence in the record.
6. **Write the report** and save the hash of every file in the run folder, so later changes show.

Three rules hold throughout:

- **The agent proposes, code checks.**
  Code checks every file the agent writes and sends back a list of what to fix.
- **Citations are quotes.**
  Code finds every quoted passage in the release and copies it from there, so no citation is invented.
- **The agent is locked in.**
  It runs in a container with no shell or network and sees the release read-only.
  Its only way out is a proxy that adds the key, allows only the agreed model, records every exchange and enforces the limits.

```mermaid
%%{init: {"theme": "base", "look": "classic", "themeVariables": {"useGradient": false, "primaryColor": "#eef2ea", "primaryBorderColor": "#7a9471", "primaryTextColor": "#2f3a2c", "lineColor": "#6b7f62", "clusterBkg": "#f6f8f4", "clusterBorder": "#9caf88", "edgeLabelBackground": "#f6f8f4"}}}%%
flowchart LR
    subgraph host["your machine"]
        MA["model-audit"]
        subgraph box["containers: no shell, no network"]
            PI["pi agent<br/>reads the release,<br/>writes its answers"] -- "local port" --> FW["forwarder"]
        end
        PX["proxy<br/>adds the key,<br/>allows one model,<br/>records every exchange,<br/>enforces the limits"]
    end
    MA -- "prompts" --> PI
    FW -- "Unix socket" --> PX
    PX -- "HTTPS" --> ASU["ASU model gateway"]
```

The agent is [pi](https://pi.dev), a minimal open-source coding agent that can only read, search, list and write files.
The models are open-weight models on Arizona State University's Research Computing gateway, the only model API model-audit talks to.

## Requirements

- Linux, with Docker, `make` and `git`
- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- An API key for ASU Research Computing's model gateway
- Optional: Poppler's `pdftotext`, to make PDF documentation readable

## Setup

Run `make setup`, then put your key into `.env`, which it creates:

| Key | Needed | What it is |
| --- | --- | --- |
| `ASU_RC_API_KEY` | yes | your API key for the gateway |
| `ASU_RC_API_BASE_URL` | no | if set, it must be `https://openai.rc.asu.edu/v1` |

Environment variables of the same name take precedence over `.env`.
Only the proxy reads the key: the agent never sees it, and no run folder contains it.

## Usage

| Command | What it does |
| --- | --- |
| `make setup` | installs the tool, builds pi's image, pulls the forwarder's |
| `make release FROM=<CoMSES URL or folder>` | makes a release in `releases/`; a git checkout gives exactly its commit |
| `make audit RELEASE=<name>` | starts an audit in `runs/` and follows it; Ctrl-C stops following, not the audit |
| `make watch` | follows the newest audit again |
| `make stop` | stops the newest audit; what it finished is still written to its run folder |
| `make test` | lint, types and every test |

`EXCLUDE=<paths>` leaves files or folders out of a release; the report names them, so a missing file is not blamed on the authors.
`make help` lists every option.

An audit takes from 40 minutes to two hours; read `runs/<run>/report.md` first.
[EXAMPLE-WALKTHROUGH.md](EXAMPLE-WALKTHROUGH.md) audits the Helbing-Molnar model step by step, and [example_runs/](example_runs/) holds three finished runs of it.
Start with the newest, [helbing-molnar-1995-75b0375-20261206-070638](example_runs/helbing-molnar-1995-75b0375-20261206-070638/report.md); the first two predate two fixes: their reports leave the issues call out of the spend and list the files withheld from the agent as unread.

## Models and limits

[llm_config.toml](llm_config.toml) sets each step's model and reasoning level, and how many model calls and minutes each step and the whole audit may use.
Steps can run on different models.
The file is checked before an audit starts, and each mistake is named with its place, such as `steps.check_claim.model`.

## When an audit fails

The last lines of `make watch` say which step stopped and why; `runs/<run>/result.json` and `runs/<run>.log` hold the details.

| `make watch` shows | Likely cause | What to change in [llm_config.toml](llm_config.toml) |
| --- | --- | --- |
| `cut at the call limit` | the model writes too slowly for one long answer | raise `call_seconds`, or pick a faster model |
| `the session ended (time_ceiling)` | the step used all its minutes | raise that step's `minutes` |
| `pi stopped waiting for it` or `status 503` | the gateway has no capacity for the model | try later, or pick another model |
| `not accepted after N fix rounds` | the model could not meet the checks | read `checks.jsonl`; try another model or reasoning level |

In December 2026 the gateway served about 5 to 10 tokens per second, hence the long limits.

## Limitations

These are the limits of the code as it stands.

**Getting a release in**
- Downloads come only from CoMSES, by a versioned release URL or a review link: at most 200 MB of archive, 1 GB unpacked and 10,000 files, with no links, special files or encryption.
- A release from a folder or a commit is refused if it contains symbolic links; a commit gives its committed files only, without the contents of git submodules.

**File formats**
- Documentation the agent can read and cite: `.md`, `.rst`, `.txt`, README files, and text taken from PDFs (needs `pdftotext`; at most 250 pages and 90 seconds, and only PDFs with a text layer), web pages, notebook text cells and `.nlogo` Info tabs.
  Web pages, notebooks and `.nlogo` files over 2 MB, and any document whose text comes to over 2 MB, give no readable text.
- Word files (`.docx`) count as documentation, but they are compressed, so the agent sees only garbled bytes; `.odt`, `.rtf`, `.tex`, `.Rmd` and `.qmd` are not recognised as documentation, so claims made only there cannot be cited; the Info tab of a `.nlogox` (NetLogo 7) model is not extracted.
- Images and figures never reach the model, since pi leaves them out for models that take only text, and binary data (`.parquet`, `.npy`, `.npz`, `.xlsx`) reaches the agent as garbled bytes; neither can support a finding.
- Code is recognised for NetLogo, Python, R, Julia, Java, C, C++, JavaScript, TypeScript, MATLAB and notebooks; code in other languages is listed as "other" but can still be cited.
- Prose inside a code file, such as a NetLogo Info tab or a notebook's text cells, counts as code, and results saved as `.txt` outside a `data` folder count as documentation and cannot support a finding.

**Reading files**
- Files are read as UTF-8: in any other encoding, each character beyond plain ASCII shows as a replacement character, and a quote must copy it as shown.
- The agent reads at most 2,000 lines or 50 KB per call, and search results are cut at 500 characters per line; a quote over 30 lines is marked as long.
- A single line over 50 KB cannot be read at all: pi offers a shell command instead, and the agent has no shell.
- A file that is quoted is read whole into memory, however large it is.

**Agent sessions**
- pi's compaction is off, so a whole session must fit the model's context window (262,144 tokens for the models in [llm_config.toml](llm_config.toml)), and every file the agent writes must fit one reply (`output_tokens`, 16,384).
- pi gives up on a call that stays silent for 300 seconds and retries it up to 3 times; the retries count toward the step's calls.
- At most 8 candidate claims are found and at most 5 checked; the issues for the authors hold at most 10 points and 6 questions about method.

**The machine**
- Linux on x86-64 with Docker, run as a user other than root; the proxy reaches the containers through a Unix socket mounted into the forwarder, and model-audit has only been run with Docker Engine on Linux.
- All selected claims are checked at once: up to 5 pi containers (1 CPU and 1 GiB each) and 5 forwarders (256 MiB each).

**Runs**
- A stopped or failed audit cannot be resumed; a new run starts from the beginning.
- `make watch` and `make stop` assume one audit at a time; each run keeps its own copy of the release.

## For developers

| Module | What it does |
| --- | --- |
| [cli.py](src/model_audit/cli.py) | the `model-audit` command line that the `make` targets call |
| [audit.py](src/model_audit/audit.py) | runs the steps in order and seals the run folder |
| [capture/](src/model_audit/capture/) | step 1: downloads or prepares a release and turns documents into text |
| [find_claims.py](src/model_audit/find_claims.py) | step 2: the agent session that finds the claims, and the checks of its three files |
| [investigate.py](src/model_audit/investigate.py) | step 3: one agent session per claim, and the check of its findings |
| [record.py](src/model_audit/record.py) | step 4: builds the audit record from the accepted files |
| [points.py](src/model_audit/points.py) | step 5: the model call that drafts the issues for the authors |
| [report.py](src/model_audit/report.py) | step 6: writes the report from the record |
| [pi.py](src/model_audit/pi.py) | runs one agent session and its correction loop, and writes pi's settings files |
| [containers.py](src/model_audit/containers.py) | starts and locks down pi's container and the forwarder |
| [gateway.py](src/model_audit/gateway.py) | the proxy: adds the key, enforces the limits, records every call |
| [config.py](src/model_audit/config.py) | reads and checks [llm_config.toml](llm_config.toml) |
| [quotes.py](src/model_audit/quotes.py) | finds each quote in the release and turns it into a citation |
| [progress.py](src/model_audit/progress.py) | starts an audit in the background, follows it and stops it |
| [common.py](src/model_audit/common.py) | what every step shares: file hashes, record types, the run folder's names |
| [prompts/](src/model_audit/prompts/) | every text sent to a model |

The tests use a stand-in for the model API; `make test` runs them all, including those that start containers.

A run folder holds:

| Path | Content |
| --- | --- |
| `report.md`, `audit.json` | the report, and the record it is written from |
| `result.json` | how each step ended |
| `llm_config.toml`, `run.json` | the configuration as written, and the hashes of everything the agent saw |
| `bundle/`, `release/`, `agent/` | the release as the agent saw it, the release's own records, and pi's settings files |
| `find-claims/`, `claims/<claim>/`, `points/` | each session's files, model requests and replies, and checks |
| `manifest.json` | the hash of every file, written last |

## License

MIT; see [LICENSE](LICENSE).
