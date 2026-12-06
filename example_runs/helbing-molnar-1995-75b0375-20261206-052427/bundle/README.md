# Helbing 1995 Social Force Model Implementation

This repository contains a Julia implementation and a native NetLogo 7.0.4 artifact of the Social Force Model for pedestrian dynamics, based on work by Dirk Helbing and Péter Molnár (1995).

The NetLogo implementation is a partial implementation that passes mechanics-focused headless tests under pinned NetLogo 7.0.4; it is not a validated full replication or a Julia-parity claim.

Versioning is intentionally split: the repository and NetLogo harness are version 0.2.0, while the Julia package in `src/julia/` remains version 0.1.0.

## Overview

The Social Force Model describes pedestrian motion as the result of driving, repulsive, and stochastic forces. The implementations in this repository are simplified partial replications aimed at reproducible mechanics rather than a verbatim reproduction of every published detail.

### Key Features
- **Desired Velocity**: `desired_speed` is the maximum target speed used to initialize desired velocity and clamp motion.
- **Pedestrian Repulsion**: Exponential surface-distance repulsion; `interaction_range` acts as the decay length, and forces are computed as all-pairs O(N²).
- **Boundary Handling**: Finite wall force plus radius-aware hard confinement to keep agents inside the domain.
- **Stochasticity**: Runtime fluctuations to simulate human behavioral variability.
- **Attractive Forces**: Optional target-based attraction.

### NetLogo implementation
- Native wrapper: `src/netlogo/helbing_social_force.nlogox`
- Canonical code: `src/netlogo/helbing_social_force.nls`
- Headless self-tests: `src/netlogo/tests/self_tests.nls`

The NetLogo model includes desired-velocity relaxation, exponential surface-distance pedestrian repulsion, anisotropic perception, finite boundary forces, Gaussian noise, speed clamping, deterministic seeded setup, corridor and bottleneck scenarios, and swept bottleneck nonpenetration.

Limitations: no lane-formation or oscillation validation, no numerical parity claim, random initial overlap remains possible, no hard contact/collision resolution, no optional attraction term, and parameter/scenario defaults may differ from Julia unless explicitly aligned.

## Quickstart

### Prerequisites
- [Julia](https://julialang.org/) 1.12.x
- Docker and Docker Compose for the packaged workflow

### Command interface
From the repository root:

```bash
make build
make test
make check
make citation
make julia-build
make julia-run
make julia-test
make netlogo-build
make netlogo-test
```

`make build` builds both images, `make test` runs both language suites, and `make check` is an alias for `make test`.

The committed `CITATION.cff` file is the citation metadata source of truth. `make citation` validates it with the pinned `ghcr.io/scicodes/cffconvert:v2026.08@sha256:ad36c8d5e237605f260f380e762a58f76049d93305cddcb3ad6cd9f0a986957c` image.

Compose services and images:
- `julia` → `helbing-social-force-julia:latest`
- `netlogo` → `helbing-social-force-netlogo:latest`
- `citation` → `ghcr.io/scicodes/cffconvert:v2026.08@sha256:ad36c8d5e237605f260f380e762a58f76049d93305cddcb3ad6cd9f0a986957c`

Language-specific workflows use the peer targets: `julia-*` for the Julia package and `netlogo-*` for the NetLogo harness.

Or load the package directly:

```julia
using Pkg
Pkg.activate("src/julia")
Pkg.instantiate()
using HelbingSocialForce

# Run a default simulation
final_model = run_simulation(steps=100, n_agents=40)
```

The implementation uses synchronous stepping only through `run_steps!`/run APIs and collects snapshots at the configured intervals; if the interval does not divide the requested steps, the final snapshot includes the remainder.

## NetLogo validation

Pinned NetLogo 7.0.4 headless evidence is recorded from `make netlogo-test` on 2026-08-16. The documented pass set covers format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio check, boundary/confinement checks, swept bottleneck nonpenetration, one BehaviorSpace `go` step, and the `self-tests-passed?` sentinel.

NetLogo source and harness inputs are `src/netlogo/helbing_social_force.nlogox`, `src/netlogo/helbing_social_force.nls`, and `src/netlogo/tests/self_tests.nls`.

## Citation

Software citation and the original paper reference are both encoded in the committed `CITATION.cff` file.

## Source paper

This model is based on the following publication:

**Helbing, D., & Molnár, P. (1995).** *Social force model for pedestrian dynamics*. Physical Review E, 51(5), 4282-4286.
DOI: [10.1103/PhysRevE.51.4282](https://doi.org/10.1103/PhysRevE.51.4282)

## Affiliations

This project is developed as part of the following initiatives:
- **To Be Fair**: [https://www.tobefair.org](https://www.tobefair.org) - An initiative dedicated to fairness, transparency, and reproducibility in computational modeling.
- **Open Modeling Foundation**: [https://www.openmodelingfoundation.org](https://www.openmodelingfoundation.org) (ROR: [https://ror.org/01p0n4966](https://ror.org/01p0n4966)) - Promoting open standards and best practices for the creation and sharing of computational models.

## Implementation artifacts

The Julia implementation is in `src/julia/`. Implementation documentation is in `omf-artifacts/implementation/julia/`:
- `plan.md` — detailed implementation plan
- `tasks.md` — implementation task tracking
- `module-mapping.md` — mapping from conceptual model entities to code structures
- `verification-plan.md` — verification strategy with smoke, numerical, integration, and regression tests

NetLogo artifacts and documentation live in `src/netlogo/` and `omf-artifacts/implementation/netlogo/`.
