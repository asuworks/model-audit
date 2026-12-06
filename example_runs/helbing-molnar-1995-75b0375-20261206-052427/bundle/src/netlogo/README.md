# NetLogo source

## Current model
- `helbing_social_force.nlogox` (native NetLogo 7.0.4 wrapper)
- `helbing_social_force.nls` (canonical production code)
- `tests/self_tests.nls` (headless mechanics tests)

## How to run
1. Open `src/netlogo/helbing_social_force.nlogox` in NetLogo 7.0.4.
2. Use `setup-defaults` for the GUI default state, or set parameters first and then call `setup`.
3. Press `go`, or run `run-self-tests` for headless assertions.

## Commands
- `make netlogo-build` — build the NetLogo container image.
- `make netlogo-test` — run the pinned NetLogo 7.0.4 headless checks.
- `make test` — run the repository-wide Julia + NetLogo aggregate.
- `make check` — alias for `make test`.

## Scope
This is a partial implementation that passes mechanics-focused headless tests under pinned NetLogo 7.0.4. It intentionally does not claim lane-formation or oscillation validation, numerical parity, or resolved initial-overlap rejection.

## Evidence
Headless evidence was recorded on 2026-08-16 via `make netlogo-test`.

## Traceability
Implementation notes and line references live under the project-root documentation path `<project-root>/omf-artifacts/implementation/netlogo/`.
