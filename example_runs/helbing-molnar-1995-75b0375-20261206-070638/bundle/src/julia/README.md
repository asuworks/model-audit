# Helbing social-force model (Julia / Agents.jl)

This directory contains the Julia package for a simplified partial replication of the pedestrian social-force model described in Helbing and Molnár (1995).

The separate NetLogo artifact passes mechanics-focused headless tests under pinned NetLogo 7.0.4; neither implementation is presented as a validated full replication.

## Status
- Package version: 0.1.0
- Package entrypoint: `using HelbingSocialForce`
- Internal stepping helper: `run_steps!`
- Mechanics-focused verification; emergent lane/oscillation claims are not established by the current tests

## Prerequisites
- Julia 1.12 or newer
- The `Agents.jl` package

## Setup
From this directory, run:

```julia
using Pkg
Pkg.instantiate()
```

Then run the example script:

```julia
julia --project=. scripts/run_simulation.jl
```

## Docker usage
From the repository root, use the Julia peer targets:

```bash
make julia-build
make julia-run
make julia-test
```

The root `make build` and `make test` targets are aggregates over the Julia and NetLogo peers.

Low-level container command:

```bash
docker compose run --rm julia
```

## Notes
Repulsion is exponential in surface distance, with `interaction_range` acting as the decay length. Pedestrian interaction forces are computed all-pairs (O(N²)), not via a cutoff neighborhood.

Boundary handling uses a finite repulsive wall force plus radius-aware hard confinement to prevent out-of-domain motion.

The bottleneck scenario uses continuous wall segments and a nonpenetration rule at the doorway/walls.

Snapshot collection is synchronous and only happens through the run APIs and the internal `run_steps!` helper; if the requested step count leaves a remainder, a final snapshot records it.

## Implementation artifacts
The following project-root documentation paths identify the artifacts documenting the implementation's traceability and verification:
- `<project-root>/omf-artifacts/implementation/julia/module-mapping.md` — maps conceptual model entities, state variables, mechanisms, and parameters to their code locations, and documents deviations from the conceptual model.
- `<project-root>/omf-artifacts/implementation/julia/verification-plan.md` — defines the verification strategy with smoke tests, numerical sanity checks, and qualitative behavior tests.
- `<project-root>/omf-artifacts/implementation/julia/plan.md` — detailed implementation plan.
- `<project-root>/omf-artifacts/implementation/julia/tasks.md` — implementation task tracking.
