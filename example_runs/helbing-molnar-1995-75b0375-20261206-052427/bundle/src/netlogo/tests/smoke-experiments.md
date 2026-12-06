# NetLogo smoke experiments

## Status
- Pinned to NetLogo 7.0.4
- Last updated: 2026-08-16

## Headless evidence
The current mechanics-focused evidence was recorded with `make netlogo-test` on 2026-08-16.

## What passes
- Native `.nlogox` loads and compiles under NetLogo 7.0.4.
- `setup-defaults` followed by `setup` succeeds.
- `run-self-tests` passes and leaves `self-tests-passed? = true`.
- One BehaviorSpace `go` step succeeds with the sentinel metric included.
- The desired-force test starts from zero velocity before matching desired velocity.

## Self-test coverage
The separate `src/netlogo/tests/self_tests.nls` file exercises:
- setup count/bounds
- desired force
- exponential surface-distance ratio
- repulsion direction/decay
- anisotropy
- boundary interior/monotonic/symmetry
- post-confinement velocity
- deterministic fingerprint
- one-tick execution
- two-phase snapshot regression
- bottleneck left/right passage
- diagonal tunneling blocked
- centerline vertical entry handled
- high-speed passage
- invalid doorway width rejection

## Manual smoke workflow
1. Open `src/netlogo/helbing_social_force.nlogox` in NetLogo 7.0.4.
2. Press `setup-defaults`.
3. Confirm `count pedestrians` matches `pedestrian-count`.
4. Run `run-self-tests` or execute the BehaviorSpace smoke experiment.
5. Confirm the tick counter advances on a single `go` step.
6. The BehaviorSpace setup commands are `set-default-parameters`, `setup`, `set self-tests-passed? false`, `run-self-tests`, `set-default-parameters`, `setup`.

## Current limitations
- No lane-formation or oscillation validation.
- No numerical parity claim against Julia.
- Random initial overlap remains possible.
- No hard collision/contact resolution.
- No optional attraction term.
