# Audit of a model release, version 75b0375

Release: https://github.com/comses-education/helbing-molnar-1995 (version 75b0375)
Excluded from the release when it was made, so not seen by the audit: `omf-artifacts`.
Withheld from the agent as instructions for AI coding assistants: `.github/prompts/refactor-julia.md`, `AGENTS.md`.
Made by: pi 1.6.0 with read, grep, find, ls and write, in a chain of checked steps: claims found by deepseek-v4-1-flash at medium reasoning, each claim checked by kimi-k3-1-pro at medium reasoning, issues for the authors drafted by kimi-k3-1-pro at medium reasoning.
Static inspection only: nothing submitted was run.

## In short

- **Purpose, as the audit read it:** The release documents two implementations (a Julia/Agents.jl package and a native NetLogo 7.0.4 artifact) of the Helbing and Molnár (1995) social force model of pedestrian motion, offered as simplified partial replications whose stated aim is reproducible force and integration mechanics rather than a verbatim, validated reproduction of published crowd behavior.
- **Claims checked:** 5 of the 8 claims found in the documentation, chosen as the most central; evidence cited from CITATION.cff, Makefile, docker-compose.yml, src/julia/src/HelbingSocialForce.jl, src/netlogo/Dockerfile, src/netlogo/helbing_social_force.nlogox, src/netlogo/helbing_social_force.nls, src/netlogo/tests/run-headless.sh, src/netlogo/tests/self_tests.nls.
- **Status of the checked claims:** 2 apparent conflict; 1 insufficient evidence; 2 apparent support.

## Points to raise with the authors

| # | Point | Touches |
| --- | --- | --- |
| 1 | The reported verification is not auditable from the release: the dated NetLogo 7.0.4 pass claim has no saved log, table, or per-check output because the harness deletes its temporary files, and no `make julia-test` outcome is documented. | claim-006 |
| 2 | The five-term equation of motion is not a valid shared description of both implementations: it includes target attraction, Julia accumulates that term (returning zero without a target), but NetLogo's total force contains only desired, pedes [cut] | claim-001 |
| 3 | The documentation's statement that `desired_speed` is both the desired-velocity scale and maximum motion speed is false for NetLogo, which initializes with `desired-speed = 1.3` but clamps velocity using the separate `max-speed = 1.8`, unli [cut] | claim-002 |
| 4 | The documentation refers to implementation and verification documents under `omf-artifacts/implementation/julia/` and `omf-artifacts/implementation/netlogo/`, but those paths are absent from the release. | claim-006 |
| 5 | The mechanics specification is not self-contained or consistently scoped: it omits definitions for relaxation time and several force, confinement, and doorway forms or parameters, while `docs/mods.md` is introduced as a Julia description bu [cut] | claim-001, claim-002, claim-003, claim-004 |

### 1. The reported verification is not auditable from the release: the dated NetLogo 7.0.4 pass claim has no saved log, table, or per-check output because the harness deletes its temporary files, and no `make julia-test` outcome is documented.

| Where | What it says |
| --- | --- |
| `README.md:77` | Pinned NetLogo 7.0.4 headless evidence is recorded from `make netlogo-test` on 2026-08-16. The documented pass set covers format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio ch [cut] |
| claim-006, support limit | The evidence is a dated assertion by the author; no raw logs or transcripts are included in the release, and no equivalent pass record exists for the Julia suite. |
| claim-006, check's limitation | No saved NetLogo log, BehaviorSpace CSV, JSON status line, or timestamped run artifact is included; the temporary outputs described by the harness are absent from the release. |
| `src/netlogo/tests/run-headless.sh:8-15` | tmpdir="$(mktemp -d)" cleanup() { rm -rf "$tmpdir" } trap cleanup EXIT table_file="$tmpdir/table.csv" log_file="$tmpdir/netlogo.log" |
| `src/netlogo/tests/run-headless.sh:109-112` | if (last_self != "true") { print "final-self-tests-not-passed" > "/dev/stderr" exit 7 } |
| open question | No Julia-side test evidence is documented: the repository documents pass sets and self-test coverage only for the pinned NetLogo 7.0.4 harness, and the Julia README gives no recorded result for `make julia-test`, so verification support for [cut] |
| open question | The documentation lists self-test items as "exercises" (coverage) rather than reporting each item's individual pass/fail, so per-item evidence is inferred from the overall `self-tests-passed? = true` sentinel. |
| open question | The release records verification evidence only for the pinned NetLogo 7.0.4 harness; the Julia package's status (`make julia-test`) is not documented, so the central purpose "reproducible mechanics" is documented as reaching only one of the [cut] |

- **Why it matters:** This leaves the central reproducible-mechanics objective supported by author assertion rather than inspectable run evidence, and the reported `self-tests-passed? = true` sentinel does not provide inspectable per-item outcomes.
- **To ask:** Provide dated raw NetLogo logs and tables with per-check results for the pinned environment, plus equivalent Julia test commands, environment details, and saved results.

### 2. The five-term equation of motion is not a valid shared description of both implementations: it includes target attraction, Julia accumulates that term (returning zero without a target), but NetLogo's total force contains only desired, pedestrian, boundary, and noise terms.

| Where | What it says |
| --- | --- |
| `docs/mods.md:17-25` | The motion of each pedestrian $n$ is governed by a nonlinear equation of motion: $$\frac{d \mathbf{v}_n}{d t} = \frac{\mathbf{v}_n^0 \mathbf{e}_n - \mathbf{v}_n}{\tau} + \sum_p \mathbf{F}_{np} + \sum_B \mathbf{F}_{nB} + \sum_i \mathbf{F}_{n [cut] |
| claim-001, ambiguity | Attraction is called optional in prose but appears as an unconditional term in the equation. |
| `src/julia/src/HelbingSocialForce.jl:231-252` | function compute_force(agent::PedestrianState, states::Vector{PedestrianState}, params::ModelParameters, rng::Random.AbstractRNG, model) total_force = compute_desired_force(agent, params) total_force += compute_target_attraction(agent, para [cut] |
| `src/julia/src/HelbingSocialForce.jl:184-195` | function compute_target_attraction(agent::PedestrianState, params::ModelParameters) if params.target_position === nothing return ZERO_VECTOR end target_diff = params.target_position - agent.pos dist_to_target = norm(target_diff) if dist_to_ [cut] |
| `src/netlogo/helbing_social_force.nls:191-195` | set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x) set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y) set next-vx (vx + force-x * dt) set next-vy (vy + force-y * dt) |
| `README.md:27` | Limitations: no lane-formation or oscillation validation, no numerical parity claim, random initial overlap remains possible, no hard contact/collision resolution, no optional attraction term, and parameter/scenario defaults may differ from [cut] |
| open question | Disagreement between documents about the attractive term: the mathematical specification includes $\sum_i \mathbf{F}_{ni}$, the root README and `docs/mods.md` describe attraction as optional, and `src/netlogo/README.md` lists "No optional a [cut] |
| open question | The attractive-force term remains contradictory across documents: the equation of motion includes it unconditionally, prose calls it optional, and `src/netlogo/README.md` lists "No optional attraction term" as a limitation. Whether attracti [cut] |

- **Why it matters:** The additive-force claim therefore fails for NetLogo, while the unconditional equation, optional-attraction prose, and stated NetLogo limitation leave the intended default force composition unclear.
- **To ask:** State explicitly whether the equation is Julia-only and whether attraction is enabled in any default scenario, and either qualify the shared documentation or add the missing NetLogo term.

### 3. The documentation's statement that `desired_speed` is both the desired-velocity scale and maximum motion speed is false for NetLogo, which initializes with `desired-speed = 1.3` but clamps velocity using the separate `max-speed = 1.8`, unlike Julia's `desired_speed` cap.

| Where | What it says |
| --- | --- |
| `docs/mods.md:11` | * **Desired Velocity (Driving Force):** Every pedestrian has a desired speed `desired_speed`; the implementation initializes desired velocity from the configured direction and clamps motion to that maximum speed. |
| `README.md:14` | - **Desired Velocity**: `desired_speed` is the maximum target speed used to initialize desired velocity and clamp motion. |
| `src/julia/src/HelbingSocialForce.jl:295` | new_vel = clamp_speed(state.vel + force * dt, params.desired_speed) |
| `src/netlogo/helbing_social_force.nls:68-71` | set desired-speed 1.3 set dt 0.05 set tau 0.5 set max-speed 1.8 |
| `src/netlogo/helbing_social_force.nls:217-223` | to-report limited-velocity [candidate-vx candidate-vy] let speed sqrt ((candidate-vx * candidate-vx) + (candidate-vy * candidate-vy)) let speed-cap max list max-speed 0 if speed-cap = 0 [ report list 0 0 ] if speed > speed-cap and speed > 0 [cut] |

- **Why it matters:** This misstates NetLogo's speed-limiting mechanism and undermines direct comparison of default Julia and NetLogo motion.
- **To ask:** Document the two NetLogo parameters and their distinct roles, correct the shared claim, and explain or align the cross-implementation defaults.

### 4. The documentation refers to implementation and verification documents under `omf-artifacts/implementation/julia/` and `omf-artifacts/implementation/netlogo/`, but those paths are absent from the release.

| Where | What it says |
| --- | --- |
| open question | The documentation repeatedly points to artifacts under `omf-artifacts/implementation/julia/` and `omf-artifacts/implementation/netlogo/` (plan, tasks, module-mapping, verification-plan) as the places holding the implementation and verificat [cut] |
| open question | The implementation and verification documents the READMEs point to (`omf-artifacts/implementation/julia/...` and `omf-artifacts/implementation/netlogo/...`) are absent from this release, so the documented verification strategy behind the pa [cut] |
| `README.md:77` | Pinned NetLogo 7.0.4 headless evidence is recorded from `make netlogo-test` on 2026-08-16. The documented pass set covers format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio ch [cut] |

- **Why it matters:** The documented module mapping and verification plan cannot be inspected, leaving the intended verification scope behind the reported pass set unclear.
- **To ask:** Include the referenced artifacts or replace the references with self-contained documentation of the implementation mapping and verification strategy.

### 5. The mechanics specification is not self-contained or consistently scoped: it omits definitions for relaxation time and several force, confinement, and doorway forms or parameters, while `docs/mods.md` is introduced as a Julia description but also supports apparently shared claims.

| Where | What it says |
| --- | --- |
| claim-001, ambiguity | The documentation does not define the relaxation time $\tau$ or the functional forms of $\mathbf{F}_{np}$, $\mathbf{F}_{nB}$ and $\mathbf{F}_{ni}$ in the equation itself; those appear only as prose descriptions elsewhere. |
| claim-002, ambiguity | The documentation does not state the desired-velocity relaxation time or how the configured direction is assigned per agent. |
| claim-003, ambiguity | The prefactor, magnitude and any anisotropy factor of the exponential repulsion are not given in the documentation, although anisotropic perception is listed for NetLogo. |
| claim-004, ambiguity | The documentation does not give the wall-force magnitude, the confinement rule, or the doorway geometry parameters. |
| claim-004, ambiguity | "Nonpenetration at the doorway/walls" is not distinguished from the general radius-aware hard confinement; whether they are the same rule is unclear. |
| open question | Scope of the selected specifications is not always pinned to one implementation: `claim-001`, `claim-002` and `claim-003` are documented both in the narrative `docs/mods.md` (which opens as a description of "This Julia implementation") and  [cut] |
| open question | Several NetLogo mechanisms are documented only as names in a feature list (anisotropic perception, Gaussian noise) without formulas or parameters, so no candidate could state them at a checkable level of substance. |

- **Why it matters:** A reader cannot reconstruct the intended Julia and NetLogo mechanics from the documentation alone or reliably tell which differences are deliberate, despite reproducible force and integration mechanics being the stated aim.
- **To ask:** Provide per-implementation equations, parameter and default definitions, and scenario rules, and label each specification as shared or implementation-specific.

## Open questions about method

These are for your own judgement; the audit only notes that the documentation leaves them open.

- **What operationally counts as “reproducible mechanics”: deterministic seeded stepping on one pinned platform, bitwise trajectory repeatability, or agreement across platforms, NetLogo versions, or the two implementations?**
  - open question: The documentation never defines what "reproducible mechanics" means operationally (bitwise identical trajectories on one platform, or agreement across platforms and NetLogo versions); the selected claims inherit that imprecision.
  - claim-006, check's limitation: Static inspection establishes the configured NetLogo version and checksum, not which runtime actually executed the reported runs.

- **Which implementation and default parameter set are canonical, and by what procedure should Julia and NetLogo configurations be aligned before their outputs are compared?**
  - open question: It is unclear which implementation's configuration is canonical: the README states that "parameter/scenario defaults may differ from Julia unless explicitly aligned", without naming a reference default set or the alignment procedure.
  - claim-002, check: statement: does_not_hold. Julia initializes desired velocity by scaling the configured direction to `params.desired_speed` and clamps integrated velocity to that same value. NetLogo instead initializes desired velocity from `desired-speed`  [cut]
  - `src/netlogo/helbing_social_force.nls:68-71`: set desired-speed 1.3 set dt 0.05 set tau 0.5 set max-speed 1.8
  - `src/netlogo/helbing_social_force.nls:217-223`: to-report limited-velocity [candidate-vx candidate-vy] let speed sqrt ((candidate-vx * candidate-vx) + (candidate-vy * candidate-vy)) let speed-cap max list max-speed 0 if speed-cap = 0 [ report list 0 0 ] if speed > speed-cap and speed > 0 [cut]

- **What acceptance criteria and parameter regimes give the self-tests their physical or numerical meaning, and should checks such as the exponential-ratio test be interpreted only as conformance to the implemented formula rather than validation of the 1995 model?**
  - open question: The documentation lists self-test items as "exercises" (coverage) rather than reporting each item's individual pass/fail, so per-item evidence is inferred from the overall `self-tests-passed? = true` sentinel.
  - open question: Per-item coverage is not located in code: the documentation does not say how the exponential ratio, anisotropy or bottleneck checks are parameterized, so the physical meaning of "passing" those checks is unclear from the documentation alone [cut]
  - claim-003, support limit: The reported check is a ratio check against a prescribed exponential, which tests that the implemented formula matches the specified one; it is not evidence about pedestrian behaviour.
  - claim-006, ambiguity: "Pass set" refers to checks that pass; the documentation does not report per-check output, timings, or the exact commands beyond `make netlogo-test`.
  - claim-006, ambiguity: The number of tests in the pass set is not given.

- **Given the explicit disclaimers, what explanatory use is intended for the release, and are lane formation, bottleneck oscillation, and Julia–NetLogo numerical parity future validation goals rather than supported results?**
  - open question: The documentation says emergent crowd patterns (lane formation, bottleneck oscillation) and Julia-NetLogo numerical parity are not claimed, but it does not say whether either is intended future work or whether the model is meant to be used  [cut]
  - open question: Step-1 reading confirmed against the full documentation: the release reports mechanics and integration behaviour only, and both `docs/mods.md` ("Emergent crowd patterns are not claimed here.") and the two language READMEs disclaim lane-form [cut]

## What this audit did not and could not check

- **Nothing was run.** The audit cannot say that the code produces the saved results.
- **3 of the 8 claims found were not checked;** they are listed below.
- **Documentation was compared with code only where a checked claim led there.**
- **Read by no step:** .gitignore, LICENSE, citation.bib, src/julia/Dockerfile, src/julia/Manifest.toml, src/julia/Project.toml.
- **Not assessed:** whether the model is scientifically sound or its assumptions reasonable.

## The model's questions and the claims checked

**objective-001** (objective, explicit): Provide a Julia (Agents.jl) package that replicates the core social force mechanics of the 1995 model as a simplified partial replication: desired-velocity driving with speed clamping, exponential pedestrian repulsion evaluated all-pairs, finite boundary repulsion plus radius-aware hard confinement, optional attractive forces, and stochastic fluctuations.

**objective-002** (objective, explicit): Provide a native NetLogo 7.0.4 artifact of the same model whose scope also covers anisotropic perception, Gaussian noise, deterministic seeded setup, and corridor and bottleneck scenarios with swept bottleneck nonpenetration.

**objective-003** (objective, explicit): Establish correctness through reproducible, mechanics-focused verification — deterministic seeded runs, synchronous snapshot stepping, and pinned headless self-tests under NetLogo 7.0.4 — instead of validating emergent crowd patterns such as lane formation or bottleneck oscillation.

| Claim | Answers | Statement | Status | Rows that hold | Evidence cited |
| --- | --- | --- | --- | --- | --- |
| claim-001 | objective-001, objective-002 | Each pedestrian's motion is governed by a nonlinear equation of motion in which the change in velocity is the sum of a driving term toward the desired velocity, repulsive forces from other pedestrians, repulsive forces from borders, attract [cut] | apparent conflict | 1 of 3 | code, documentation |
| claim-002 | objective-001, objective-002 | Every pedestrian has a desired speed `desired_speed`, taken as the maximum target speed: the implementation initializes the desired velocity from the configured direction and clamps motion to that maximum speed. | apparent conflict | 2 of 3 | code |
| claim-006 | objective-002, objective-003 | Headless runs under pinned NetLogo 7.0.4 recorded with `make netlogo-test` on 2026-08-16 pass, leaving `self-tests-passed? = true`, with the documented pass set covering format load/compile, setup and mechanics assertions, deterministic ste [cut] | insufficient evidence | 2 of 4 | code, documentation, environment files, metadata, other files |
| claim-003 | objective-001, objective-002 | Pedestrian–pedestrian repulsion decays exponentially with surface distance, with `interaction_range` acting as the decay length, and it is evaluated for all pairs (O(N^2)) rather than through a cutoff neighborhood. | apparent support | 4 of 4 | code |
| claim-004 | objective-001, objective-002 | Outer borders produce a finite repulsive force and the discrete move step applies radius-aware hard confinement to prevent out-of-domain motion, while the bottleneck scenario uses continuous wall segments and a nonpenetration rule at the do [cut] | apparent support | 3 of 3 | code |

## Claims found but not checked

| Claim | Statement | Why not checked |
| --- | --- | --- |
| claim-005 | Seeded runs are reproducible, the NetLogo model includes deterministic seeded setup, and the all-pairs interaction algorithm is not intended as a performance claim. | needs_reextraction: The candidate reproduces the author's sentence but joins three independent propositions: that seeded runs are reproducible, that NetLogo has deterministic seeded setup, and that all-pairs interaction is not a performance claim. The third is [cut] |
| claim-007 | The NetLogo self-tests exercise bottleneck left/right passage, blocked diagonal tunneling, centerline vertical entry, high-speed passage, and rejection of invalid doorway widths, and the documented pass set covers swept bottleneck nonpenetr [cut] | redundant: Its substance is substantially carried by claim-006, whose pass set already lists swept bottleneck nonpenetration under pinned NetLogo 7.0.4. What claim-007 adds is the item-level coverage list (left/right passage, blocked diagonal tunnelin [cut] |
| claim-008 | In the desired-force self-test, the simulation starts from zero velocity before matching the desired velocity. | peripheral: A single sentence in the "What passes" list about one mechanics check; it carries no quantitative content (no tick count, tolerance or parameter values) and its outcome is already inside the overall pass set asserted by claim-006. It suppor [cut] |
- Missed by extraction, named at selection: Runs of the implementations initialized from a fixed seed are reproducible, i.e. a seeded run reproduces the same results.

## Each claim checked

### claim-001: apparent conflict

Each pedestrian's motion is governed by a nonlinear equation of motion in which the change in velocity is the sum of a driving term toward the desired velocity, repulsive forces from other pedestrians, repulsive forces from borders, attractive forces from targets, and a stochastic fluctuation term.

- **Why it was selected:** It is the entire explanatory construction of the release: the additive equation of motion whose terms both implementations are built to reproduce. The documentation's stated purpose is to replicate the 1995 social force model, and this equation is what "the model" denotes; every other mechanism in the documentation is an interpretation of one of its terms.
- **The documentation states it at** `docs/mods.md:17-25`: The motion of each pedestrian $n$ is governed by a nonlinear equation of motion: $$\frac{d \mathbf{v}_n}{d t} = \frac{\mathbf{v}_n^0 \mathbf{e}_n - \mathbf{v}_n}{\tau} + \sum_p \mathbf{F}_{np} + \sum_B \mathbf{F}_{nB} + \sum_i \mathbf{F}_{n [cut]
- **The documentation states it at** `docs/mods.md:9`: The model treats pedestrians as autonomous agents subject to a set of additive forces. The total acceleration of a pedestrian is the result of three primary mechanisms:
- **Ambiguity in the documentation:** The documentation does not define the relaxation time $\tau$ or the functional forms of $\mathbf{F}_{np}$, $\mathbf{F}_{nB}$ and $\mathbf{F}_{ni}$ in the equation itself; those appear only as prose descriptions elsewhere.
- **Ambiguity in the documentation:** Attraction is called optional in prose but appears as an unconditional term in the equation.
- **Limit of the support it reports:** Support is a specification, not evidence: the equation defines the mechanism but the documentation reports no test that the additive decomposition reproduces any observed pedestrian behaviour.

The Julia implementation implements the stated additive driving, pedestrian-repulsion, boundary-repulsion, optional target-attraction, and stochastic terms, and both implementations update individual pedestrians from additive forces. The NetLogo implementation has driving, pedestrian, boundary, and noise terms but no target-attraction term, so the statement and the all-four-force-families condition do not hold across both implementations. No saved numerical results were available to test the decomposition dynamically.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Each pedestrian's motion is governed by a nonlinear equation of motion in which the change in velocity is the sum of a driving term toward the desired velocity, repulsive forces from other pedestrians, repulsive forces from borders, attract [cut] | does not hold |
| condition 1 | microscopic model with pedestrians treated as autonomous agents subject to additive forces | holds |
| condition 2 | all four force families plus a stochastic term are part of the specification | does not hold |

**statement: does not hold.** Julia accumulates all five named contributions and uses the resulting force to update velocity, supporting the statement there. NetLogo instead forms each force component from only desired, pedestrian, boundary, and noise terms before updating velocity, so its pedestrians have no attractive-force-from-targets contribution.

`src/julia/src/HelbingSocialForce.jl:231-252`, code, contradicts: Julia's per-pedestrian force contains driving, attraction, pairwise repulsion, boundary repulsion, and noise.
~~~
function compute_force(agent::PedestrianState, states::Vector{PedestrianState}, params::ModelParameters, rng::Random.AbstractRNG, model)
    total_force = compute_desired_force(agent, params)
    total_force += compute_target_attraction(agent, params)

    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end

    total_force += compute_boundary_force(agent, params)

    walls = compute_bottleneck_walls(model)
    if walls !== nothing
        total_force += compute_wall_repulsion(agent, walls[1], params)
        total_force += compute_wall_repulsion(agent, walls[2], params)
    end

    total_force += compute_noise_force(rng, params)
    return total_force
end
~~~

`src/julia/src/HelbingSocialForce.jl:295`, code, contradicts: The summed Julia force enters the velocity update as acceleration.
~~~
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
~~~

`src/netlogo/helbing_social_force.nls:191-195`, code, contradicts: NetLogo's acceleration sum has no attraction component.
~~~
  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)

  set next-vx (vx + force-x * dt)
  set next-vy (vy + force-y * dt)
~~~

`README.md:27`, documentation, context: The repository documentation confirms that the NetLogo limitation is the absence of optional attraction.
~~~
Limitations: no lane-formation or oscillation validation, no numerical parity claim, random initial overlap remains possible, no hard contact/collision resolution, no optional attraction term, and parameter/scenario defaults may differ from Julia unless explicitly aligned.
~~~

**condition 1: holds.** Both implementations are microscopic agent models: Julia defines Pedestrian as an Agents.jl agent and NetLogo defines a pedestrian breed. Each computes an individual pedestrian's next state from additive force components rather than evolving only aggregate variables.

`src/julia/src/HelbingSocialForce.jl:59-65`, code, supports: Julia represents every pedestrian as an autonomous Agents.jl agent with individual state.
~~~
mutable struct Pedestrian <: Agents.AbstractAgent
    id::Int
    pos::NTuple{2,Float64}
    vel::NTuple{2,Float64}
    desired_velocity::NTuple{2,Float64}
    radius::Float64
end
~~~

`src/netlogo/helbing_social_force.nls:4`, code, supports: NetLogo computes each bred pedestrian's next state from an additive per-agent force.
~~~
breed [ pedestrians pedestrian ]
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo computes each bred pedestrian's next state from an additive per-agent force.
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:191-192`, code, supports: NetLogo computes each bred pedestrian's next state from an additive per-agent force.
~~~
  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)
~~~

**condition 2: does not hold.** The Julia specification includes all four force families plus Gaussian noise, although target attraction returns zero when no target is configured. NetLogo includes configurable Gaussian noise and the other mechanical forces but omits target attraction from its total force, so this condition holds only for Julia.

`src/julia/src/HelbingSocialForce.jl:184-195`, code, contradicts: Julia specifies optional target attraction and Gaussian stochastic force.
~~~
function compute_target_attraction(agent::PedestrianState, params::ModelParameters)
    if params.target_position === nothing
        return ZERO_VECTOR
    end

    target_diff = params.target_position - agent.pos
    dist_to_target = norm(target_diff)
    if dist_to_target <= EPS
        return ZERO_VECTOR
    end
    return (target_diff / dist_to_target) * (1.0 / (dist_to_target + 1.0))
end
~~~

`src/julia/src/HelbingSocialForce.jl:199-201`, code, contradicts: Julia specifies optional target attraction and Gaussian stochastic force.
~~~
function compute_noise_force(rng::Random.AbstractRNG, params::ModelParameters)
    return SVector(randn(rng), randn(rng)) * params.noise_strength
end
~~~

`src/netlogo/helbing_social_force.nls:182-192`, code, contradicts: NetLogo has a stochastic term but its exhaustive total-force assignments contain no target-attraction term.
~~~
  let noise-scale max list noise-sigma 0
  ifelse noise-scale > 0 [
    set noise-force-x random-normal 0 noise-scale
    set noise-force-y random-normal 0 noise-scale
  ] [
    set noise-force-x 0
    set noise-force-y 0
  ]

  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)
~~~

Limitations the check recorded:
- Nothing was run; the findings describe the published source paths, not an executed reproduction.
- The release contains no saved force or trajectory outputs with which to verify the numerical contribution of each term.

Checks it suggests:
- Clarify whether the equation in docs/mods.md is intended to specify only the Julia implementation or both implementations, since the repository also publishes a deliberately partial NetLogo artifact.
- Require a NetLogo target-attraction implementation and mechanics test, or explicitly exclude attraction from that artifact's specification.
- Run focused checks with a non-null Julia target_position and nonzero noise settings in both implementations to verify the force terms dynamically.

### claim-002: apparent conflict

Every pedestrian has a desired speed `desired_speed`, taken as the maximum target speed: the implementation initializes the desired velocity from the configured direction and clamps motion to that maximum speed.

- **Why it was selected:** The driving term is the first mechanism of the equation of motion and the one that gives pedestrians a destination; `desired_speed` as the maximum target speed with motion clamped to it defines what "walking" means in both implementations, and the desired-force self-test is one of the few named mechanics outcomes.
- **The documentation states it at** `docs/mods.md:11`: * **Desired Velocity (Driving Force):** Every pedestrian has a desired speed `desired_speed`; the implementation initializes desired velocity from the configured direction and clamps motion to that maximum speed.
- **The documentation states it at** `README.md:14`: - **Desired Velocity**: `desired_speed` is the maximum target speed used to initialize desired velocity and clamp motion.
- **Ambiguity in the documentation:** The documentation does not state the desired-velocity relaxation time or how the configured direction is assigned per agent.
- **Ambiguity in the documentation:** "Clamps motion to that maximum speed" could mean clamping velocity magnitude or the per-step displacement; the documentation does not distinguish.
- **Limit of the support it reports:** No numerical result for speed clamping is reported anywhere in the documentation; the only related reported outcome is the desired-force test where velocity matches the desired velocity from rest.

Configured directions and velocity-magnitude limiting are present in both implementations. The statement's identification of `desired_speed` as the motion cap holds for Julia but not for NetLogo, which separately defaults `desired-speed` to 1.3 and `max-speed` to 1.8 and clamps to the latter. No saved numerical trajectories establish realized speed maxima, and nothing was run.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Every pedestrian has a desired speed `desired_speed`, taken as the maximum target speed: the implementation initializes the desired velocity from the configured direction and clamps motion to that maximum speed. | does not hold |
| condition 1 | a configured desired direction per pedestrian | holds |
| condition 2 | motion clamped to the configured maximum speed | holds |

**statement: does not hold.** Julia initializes desired velocity by scaling the configured direction to `params.desired_speed` and clamps integrated velocity to that same value. NetLogo instead initializes desired velocity from `desired-speed` but clamps with `max-speed`; their defaults differ (1.3 versus 1.8), so `desired_speed` is not the maximum motion speed in both implementations.

`src/julia/src/HelbingSocialForce.jl:92-99`, code, contradicts: Julia scales a configured direction to desired_speed.
~~~
function scale_desired_velocity(direction::NTuple{2,Float64}, params::ModelParameters)
    vec = as_vector(direction)
    speed = norm(vec)
    if speed <= EPS
        return ZERO_VECTOR
    end
    return (params.desired_speed / speed) * vec
end
~~~

`src/julia/src/HelbingSocialForce.jl:295`, code, contradicts: Julia's integration cap is desired_speed.
~~~
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
~~~

`src/netlogo/helbing_social_force.nls:68-71`, code, contradicts: NetLogo has distinct desired-speed and max-speed defaults.
~~~
  set desired-speed 1.3
  set dt 0.05
  set tau 0.5
  set max-speed 1.8
~~~

`src/netlogo/helbing_social_force.nls:217-223`, code, contradicts: NetLogo limits velocity magnitude to max-speed, not desired-speed.
~~~
to-report limited-velocity [candidate-vx candidate-vy]
  let speed sqrt ((candidate-vx * candidate-vx) + (candidate-vy * candidate-vy))
  let speed-cap max list max-speed 0
  if speed-cap = 0 [ report list 0 0 ]
  if speed > speed-cap and speed > 0 [
    report list ((candidate-vx / speed) * speed-cap) ((candidate-vy / speed) * speed-cap)
  ]
~~~

**condition 1: holds.** Julia normalizes each supplied direction and scales it by `desired_speed`; its standard setup supplies east/west directions per agent. NetLogo likewise creates eastbound and westbound groups with opposite desired x-components and stores the resulting desired components on each pedestrian.

`src/julia/src/HelbingSocialForce.jl:92-99`, code, supports: Configured direction determines Julia desired velocity.
~~~
function scale_desired_velocity(direction::NTuple{2,Float64}, params::ModelParameters)
    vec = as_vector(direction)
    speed = norm(vec)
    if speed <= EPS
        return ZERO_VECTOR
    end
    return (params.desired_speed / speed) * vec
end
~~~

`src/julia/src/HelbingSocialForce.jl:347-348`, code, supports: Standard Julia setup assigns an east or west direction to every agent.
~~~
        direction = i % 2 == 0 ? (1.0, 0.0) : (-1.0, 0.0)
        add_pedestrian!(model, pos, direction)
~~~

`src/netlogo/helbing_social_force.nls:115-116`, code, supports, ambiguous place: NetLogo assigns per-pedestrian desired components for opposite travel directions.
~~~
    create-pedestrian-group east-count "eastbound" blue desired-speed 0 x-min east-x-max y-min y-max 90
    create-pedestrian-group west-count "westbound" red (- desired-speed) 0 west-x-min (corridor-width - pedestrian-radius) y-min y-max 270
~~~

`src/netlogo/helbing_social_force.nls:140-141`, code, supports: NetLogo assigns per-pedestrian desired components for opposite travel directions.
~~~
    set desired-vx desired-x
    set desired-vy desired-y
~~~

**condition 2: holds.** Both implementations clamp candidate velocity magnitude to a configured cap. Julia's cap is `params.desired_speed`; NetLogo's cap is the separately configured `max-speed` (nonnegative after `max list max-speed 0`), so this generic clamping condition holds even though the statement's identity of the two speeds does not.

`src/julia/src/HelbingSocialForce.jl:116-122`, code, supports: Julia applies magnitude clamping with desired_speed during integration.
~~~
function clamp_speed(vel::SVector{2,Float64}, max_speed::Float64)
    speed = norm(vel)
    if speed > max_speed
        return (max_speed / speed) * vel
    end
    return vel
end
~~~

`src/julia/src/HelbingSocialForce.jl:295`, code, supports: Julia applies magnitude clamping with desired_speed during integration.
~~~
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
~~~

`src/netlogo/helbing_social_force.nls:197-199`, code, supports: NetLogo applies its configured max-speed cap to candidate velocity.
~~~
  let limited limited-velocity next-vx next-vy
  set next-vx item 0 limited
  set next-vy item 1 limited
~~~

`src/netlogo/helbing_social_force.nls:219-223`, code, supports: NetLogo applies its configured max-speed cap to candidate velocity.
~~~
  let speed-cap max list max-speed 0
  if speed-cap = 0 [ report list 0 0 ]
  if speed > speed-cap and speed > 0 [
    report list ((candidate-vx / speed) * speed-cap) ((candidate-vy / speed) * speed-cap)
  ]
~~~

Limitations the check recorded:
- This was static inspection only; the Julia and NetLogo tests and simulations were not executed or reproduced.
- The release contains test source but no saved trajectory or speed-summary results, so stored per-step velocity maxima could not be checked.

Checks it suggests:
- Clarify in the documentation that Julia caps at `desired_speed`, whereas NetLogo caps at the separate `max-speed` parameter.
- Run the Julia speed-clamping test and NetLogo `test-limited-velocity`, then inspect post-step velocities after boundary and bottleneck nonpenetration.
- If saved behavioral evidence is required, archive per-step speed maxima together with the configured target speed and cap for both implementations.

### claim-006: insufficient evidence

Headless runs under pinned NetLogo 7.0.4 recorded with `make netlogo-test` on 2026-08-16 pass, leaving `self-tests-passed? = true`, with the documented pass set covering format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio check, boundary/confinement checks, swept bottleneck nonpenetration, one BehaviorSpace `go` step, and the `self-tests-passed?` sentinel.

- **Why it was selected:** It is the principal result the documentation reports at all: the only recorded outcome of running the artifacts, and the one that carries the release's methodological contribution (mechanics-focused, reproducible verification rather than validation of emergent crowd patterns).
- **The documentation states it at** `README.md:77`: Pinned NetLogo 7.0.4 headless evidence is recorded from `make netlogo-test` on 2026-08-16. The documented pass set covers format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio ch [cut]
- **The documentation states it at** `src/netlogo/tests/smoke-experiments.md:13`: - `run-self-tests` passes and leaves `self-tests-passed? = true`.
- **Ambiguity in the documentation:** "Pass set" refers to checks that pass; the documentation does not report per-check output, timings, or the exact commands beyond `make netlogo-test`.
- **Ambiguity in the documentation:** The number of tests in the pass set is not given.
- **Limit of the support it reports:** The evidence is a dated assertion by the author; no raw logs or transcripts are included in the release, and no equivalent pass record exists for the Julia suite.

The NetLogo harness is configured for NetLogo 7.0.4, and `make netlogo-test` reaches a headless BehaviorSpace run containing the documented mechanics checks and a final true-sentinel requirement. The passing outcome and its 2026-08-16 recording date remain unverified: the release contains documentation asserting them, but no saved console log, BehaviorSpace table, JSON status output, or other run record.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Headless runs under pinned NetLogo 7.0.4 recorded with `make netlogo-test` on 2026-08-16 pass, leaving `self-tests-passed? = true`, with the documented pass set covering format load/compile, setup and mechanics assertions, deterministic ste [cut] | cannot tell |
| condition 1 | pinned NetLogo 7.0.4 | holds |
| condition 2 | headless run via `make netlogo-test` | holds |
| condition 3 | evidence recorded on 2026-08-16 | cannot tell |

**statement: cannot tell.** The code defines the listed self-tests, a one-step BehaviorSpace experiment, and a harness that requires the final sentinel to be true, so the intended pass set is present. However, all run outputs are temporary and none is saved in the release, leaving the asserted passing runs and final `self-tests-passed? = true` outcome unverified.

`src/netlogo/tests/self_tests.nls:3-22`, code, context: The mechanics tests and the true sentinel set only after all of them return.
~~~
to run-self-tests
  set self-tests-passed? false
  test-setup-count-bounds
  test-desired-force
  test-limited-velocity
  test-surface-distance-ratio
  test-repulsion-direction-decay
  test-anisotropy
  test-boundary-interior-monotonic-symmetry
  test-boundary-post-confinement-velocity
  test-deterministic-setup-fingerprint
  test-one-tick-execution
  test-two-phase-snapshot-regression
  test-bottleneck-left-right
  test-bottleneck-diagonal-tunneling
  test-bottleneck-centerline-vertical-entry
  test-bottleneck-high-speed
  test-invalid-gap
  set self-tests-passed? true
end
~~~

`src/netlogo/helbing_social_force.nlogox:89-100`, code, context: The experiment runs the self-tests and then permits one `go` step while recording the sentinel.
~~~
    <experiment name="helbing-social-force-self-tests" repetitions="1" sequentialRunOrder="true" runMetricsEveryStep="true" timeLimit="1">
      <setup>set-default-parameters
setup
set self-tests-passed? false
run-self-tests
set-default-parameters
setup</setup>
      <go>go</go>
      <metrics>
        <metric>ticks</metric>
        <metric>count pedestrians</metric>
        <metric>self-tests-passed?</metric>
~~~

`src/netlogo/tests/run-headless.sh:8-15`, other files, context: Both pieces of run output are created in a temporary directory removed on exit.
~~~
tmpdir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmpdir"
}
trap cleanup EXIT

table_file="$tmpdir/table.csv"
log_file="$tmpdir/netlogo.log"
~~~

`src/netlogo/tests/run-headless.sh:109-112`, other files, context: A successful harness exit requires the final self-test sentinel to be true.
~~~
  if (last_self != "true") {
    print "final-self-tests-not-passed" > "/dev/stderr"
    exit 7
  }
~~~

**condition 1: holds.** The NetLogo image defaults to version 7.0.4 and verifies the downloaded archive against a fixed SHA-256; the native model also declares NetLogo 7.0.4. The Compose build used by the test target does not override the version argument.

`src/netlogo/Dockerfile:3-5`, environment files, supports: The default runtime version and archive integrity pin.
~~~
ARG NETLOGO_VERSION=7.0.4
ARG NETLOGO_SHA256=75636b8469ea4995ec051cfbc91e525f171be84b8f959b86bc080fbff702dfbc
ARG NETLOGO_URL=https://github.com/NetLogo/NetLogo/releases/download/v${NETLOGO_VERSION}/NetLogo-${NETLOGO_VERSION}-64.tgz
~~~

`src/netlogo/helbing_social_force.nlogox:2`, code, supports: The model format declares NetLogo 7.0.4.
~~~
<model version="NetLogo 7.0.4" snapToGrid="true">
~~~

**condition 2: holds.** `make netlogo-test` invokes the `netlogo` Compose service; that service runs `run-headless.sh`, which launches `NetLogo_Console --headless` on the self-test experiment.

`Makefile:37-38`, other files, supports: The make target enters the NetLogo Compose service.
~~~
netlogo-test:
	docker compose run --build --rm --no-deps netlogo
~~~

`docker-compose.yml:18`, environment files, supports: The NetLogo service executes the headless harness.
~~~
    command: ["bash", "src/netlogo/tests/run-headless.sh"]
~~~

`src/netlogo/tests/run-headless.sh:32-36`, other files, supports: The harness performs a single-threaded headless model/experiment run.
~~~
if ! "$NETLOGO_CONSOLE" --headless \
  --model "$MODEL_FILE" \
  --experiment "helbing-social-force-self-tests" \
  --table "$table_file" \
  --threads 1 \
~~~

**condition 3: cannot tell.** The documentation states that evidence was recorded on 2026-08-16, but the only matching code-independent metadata is a release date, not a run record. Since the harness deletes its temporary table and log and the release saves neither, the files cannot establish that a run was recorded on that date.

`src/netlogo/tests/smoke-experiments.md:8`, documentation, context: The author's dated assertion, without accompanying run output.
~~~
The current mechanics-focused evidence was recorded with `make netlogo-test` on 2026-08-16.
~~~

`CITATION.cff:5`, metadata, context: The date identifies the release, not the execution time of a test.
~~~
date-released: 2026-08-16
~~~

`src/netlogo/tests/run-headless.sh:12-15`, other files, context: The run table and log are temporary rather than committed evidence.
~~~
trap cleanup EXIT

table_file="$tmpdir/table.csv"
log_file="$tmpdir/netlogo.log"
~~~

Limitations the check recorded:
- Nothing was executed, so compilation, the self-tests, and the BehaviorSpace run were not reproduced.
- No saved NetLogo log, BehaviorSpace CSV, JSON status line, or timestamped run artifact is included; the temporary outputs described by the harness are absent from the release.
- Static inspection establishes the configured NetLogo version and checksum, not which runtime actually executed the reported runs.

Checks it suggests:
- Run `make netlogo-test` with the committed Docker configuration and retain its exit code and console output, including the final JSON status.
- Preserve the BehaviorSpace table and NetLogo log before temporary-directory cleanup; verify that the final metrics include `self-tests-passed? = true`, one tick, and 40 pedestrians.
- Confirm the executed console is NetLogo 7.0.4 and that the downloaded archive matches the SHA-256 pinned in `src/netlogo/Dockerfile`.

### claim-003: apparent support

Pedestrian–pedestrian repulsion decays exponentially with surface distance, with `interaction_range` acting as the decay length, and it is evaluated for all pairs (O(N^2)) rather than through a cutoff neighborhood.

- **Why it was selected:** Exponential surface-distance repulsion with `interaction_range` as decay length is the interaction law that makes the model a social force model rather than a hard-sphere or collision model, and it is the mechanism the release's flagship verification item tests (the exponential surface-distance ratio check plus repulsion direction/decay).
- **The documentation states it at** `docs/mods.md:12`: * **Repulsive Social Forces:** Pedestrian–pedestrian repulsion decays exponentially with surface distance. `interaction_range` is the decay length, and the implementation evaluates all pairs (`O(N^2)`) rather than using a cutoff neighborhoo [cut]
- **The documentation states it at** `README.md:15`: - **Pedestrian Repulsion**: Exponential surface-distance repulsion; `interaction_range` acts as the decay length, and forces are computed as all-pairs O(N²).
- **Ambiguity in the documentation:** The documentation writes the cost as `O(N^2)` in `docs/mods.md` and O(N²) in the READMEs; the same statement, but the notation differs between files.
- **Ambiguity in the documentation:** The prefactor, magnitude and any anisotropy factor of the exponential repulsion are not given in the documentation, although anisotropic perception is listed for NetLogo.
- **Limit of the support it reports:** The reported check is a ratio check against a prescribed exponential, which tests that the implemented formula matches the specified one; it is not evidence about pedestrian behaviour.

Both implementations support the statement: Julia uses an exponential of negative surface distance divided by `interaction_range`, and NetLogo uses the equivalent form with `pedestrian-repulsion-range`. For every focal pedestrian, each implementation iterates over the complete pedestrian collection and skips only itself, so the force evaluation is all-pairs O(N²), with no cutoff neighborhood. The findings are static source-code findings; no saved force values, timings, or newly executed test results establish runtime behavior.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Pedestrian–pedestrian repulsion decays exponentially with surface distance, with `interaction_range` acting as the decay length, and it is evaluated for all pairs (O(N^2)) rather than through a cutoff neighborhood. | holds |
| condition 1 | repulsion computed between all pedestrian pairs | holds |
| condition 2 | no cutoff neighborhood | holds |
| condition 3 | `interaction_range` used as the decay length | holds |

**statement: holds.** Julia evaluates repulsion strength times a perception weight times `exp(-effective_surface_distance / decay_length)`, where surface distance subtracts both radii and decay length is `interaction_range`; its force loop covers every other state for every agent. NetLogo likewise exponentiates `(radius_focal + radius_neighbor - separation) / range-safe` and loops over the full ordered pedestrian list, giving directed all-pairs O(N²) evaluation without a distance cutoff.

`src/julia/src/HelbingSocialForce.jl:149-160`, code, supports: Julia exponential surface-distance law and its decay length
~~~
function compute_interaction_force(agent::PedestrianState, other::PedestrianState, params::ModelParameters)
    diff = agent.pos - other.pos
    dist = norm(diff)
    if dist <= EPS
        return ZERO_VECTOR
    end
    effective_surface_distance = dist - (agent.radius + other.radius)
    decay_length = max(params.interaction_range, EPS)
    weight = perception_weight(agent, other, params)
    scale = params.repulsion_strength * weight * exp(-effective_surface_distance / decay_length)
    return scale * (diff / dist)
end
~~~

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: Julia computes interactions against all other states for every focal state
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/julia/src/HelbingSocialForce.jl:310`, code, supports: Julia computes interactions against all other states for every focal state
~~~
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
~~~

`src/netlogo/helbing_social_force.nls:251-252`, code, supports: NetLogo exponential surface-distance law and its decay range
~~~
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo evaluates every non-self pair for every focal pedestrian
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:170-172`, code, supports: NetLogo evaluates every non-self pair for every focal pedestrian
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
~~~

**condition 1: holds.** In Julia, `compute_force` is called for every state and its inner loop adds a force from every state with a different ID. NetLogo similarly calls `compute-next-state` for every focal pedestrian and iterates over every ordered neighbor, excluding only the focal ID; thus both compute all N(N−1) directed pairs.

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: Julia's per-agent all-pairs repulsion loop
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/julia/src/HelbingSocialForce.jl:310`, code, supports: Julia's per-agent all-pairs repulsion loop
~~~
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo's per-agent all-pairs repulsion loop
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:170-176`, code, supports: NetLogo's per-agent all-pairs repulsion loop
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
      set pedestrian-force-x (pedestrian-force-x + item 0 pair-force)
      set pedestrian-force-y (pedestrian-force-y + item 1 pair-force)
    ]
  ]
~~~

**condition 2: holds.** Both inner loops traverse the complete supplied pedestrian collections and filter only self-pairs. Neither loop has a distance threshold or neighborhood query before calling the pair-force function, so neither implementation uses a cutoff neighborhood.

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: The complete Julia state list is used with only a self-pair exclusion
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/netlogo/helbing_social_force.nls:170-176`, code, supports: The complete NetLogo pedestrian list is used with only a self-pair exclusion
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
      set pedestrian-force-x (pedestrian-force-x + item 0 pair-force)
      set pedestrian-force-y (pedestrian-force-y + item 1 pair-force)
    ]
  ]
~~~

**condition 3: holds.** Julia sets `decay_length = max(params.interaction_range, EPS)` and divides surface distance by it inside the exponential. NetLogo has no variable literally named `interaction_range`; its counterpart `pedestrian-repulsion-range` is safeguarded as `range-safe` and used in the same denominator, equivalently `exp(-surface_distance / range)`.

`src/julia/src/HelbingSocialForce.jl:155-158`, code, supports: `interaction_range` is the Julia exponential's decay length
~~~
    effective_surface_distance = dist - (agent.radius + other.radius)
    decay_length = max(params.interaction_range, EPS)
    weight = perception_weight(agent, other, params)
    scale = params.repulsion_strength * weight * exp(-effective_surface_distance / decay_length)
~~~

`src/netlogo/helbing_social_force.nls:251-252`, code, supports: `pedestrian-repulsion-range` is the NetLogo exponential's decay length
~~~
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)
~~~

Limitations the check recorded:
- Nothing was run, so the documented tests and their exponential-ratio assertions were not independently reproduced.
- O(N²) is established from the nested complete-pedestrian loops, not from saved timings or empirical scaling measurements.

Checks it suggests:
- Run the Julia and NetLogo test suites and confirm that their exponential surface-distance ratio tests pass with the current sources.
- If empirical quadratic scaling matters, time force evaluation over increasing pedestrian counts rather than relying only on the loop structure.

### claim-004: apparent support

Outer borders produce a finite repulsive force and the discrete move step applies radius-aware hard confinement to prevent out-of-domain motion, while the bottleneck scenario uses continuous wall segments and a nonpenetration rule at the doorway and walls.

- **Why it was selected:** Boundary confinement is the mechanism that keeps the replication inside its domain, and the doorway/wall nonpenetration construction is what makes the corridor and bottleneck scenarios — the only spatial configurations the documentation names — checkable in the released artifact.
- **The documentation states it at** `docs/mods.md:13`: * **Boundary Handling:** Outer borders produce a finite repulsive force, and the discrete move step applies radius-aware hard confinement to prevent out-of-domain motion.
- **The documentation states it at** `src/julia/README.md:51`: Boundary handling uses a finite repulsive wall force plus radius-aware hard confinement to prevent out-of-domain motion.
- **The documentation states it at** `src/julia/README.md:53`: The bottleneck scenario uses continuous wall segments and a nonpenetration rule at the doorway/walls.
- **Ambiguity in the documentation:** The documentation does not give the wall-force magnitude, the confinement rule, or the doorway geometry parameters.
- **Ambiguity in the documentation:** "Nonpenetration at the doorway/walls" is not distinguished from the general radius-aware hard confinement; whether they are the same rule is unclear.
- **Limit of the support it reports:** The boundary/confinement checks are listed as part of the pass set and the self-test coverage, but the documentation gives no measured penetration or domain-exit figures.

Both the Julia and NetLogo implementations contain finite repulsive wall-force calculations, radius-aware outer-domain clamping, two wall segments separated by a doorway, and bottleneck crossing confinement. The statement and both conditions therefore hold at the level of the released code. The source tests exercise these mechanisms, but no saved numerical trajectories or headless result tables are included to confirm runtime behavior independently.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Outer borders produce a finite repulsive force and the discrete move step applies radius-aware hard confinement to prevent out-of-domain motion, while the bottleneck scenario uses continuous wall segments and a nonpenetration rule at the do [cut] | holds |
| condition 1 | finite repulsive wall force plus radius-aware hard confinement | holds |
| condition 2 | bottleneck geometry built from continuous wall segments with a doorway | holds |

**statement: holds.** Julia computes a normalized, bounded border repulsion, clamps each proposed outer-domain position using the agent radius, and constructs and confines motion across two bottleneck wall segments. NetLogo likewise calculates finite segment forces and applies radius-aware outer and swept bottleneck confinement around its doorway.

`src/julia/src/HelbingSocialForce.jl:164-170`, code, supports: Julia border repulsion is zero beyond the margin and reaches the finite configured strength at the wall.
~~~
function boundary_push(distance_to_wall::Float64, margin::Float64, strength::Float64)
    if margin <= 0.0 || distance_to_wall >= margin
        return 0.0
    end
    scaled = (margin - distance_to_wall) / margin
    return strength * (exp(scaled) - 1.0) / (exp(1.0) - 1.0)
end
~~~

`src/julia/src/HelbingSocialForce.jl:101-109`, code, supports: Julia outer-domain limits include the pedestrian radius.
~~~
function clamp_position_to_domain(pos::SVector{2,Float64}, params::ModelParameters, radius::Float64)
    lower_x = radius
    upper_x = params.width - radius
    lower_y = radius
    upper_y = params.height - radius
    x = lower_x <= upper_x ? clamp(pos[1], lower_x, upper_x) : params.width / 2.0
    y = lower_y <= upper_y ? clamp(pos[2], lower_y, upper_y) : params.height / 2.0
    return SVector(x, y)
end
~~~

`src/julia/src/HelbingSocialForce.jl:226-228`, code, supports: Julia represents the bottleneck as lower and upper vertical segments separated by the doorway gap.
~~~
    lower_segment = (x = wall_x, y_min = 0.0, y_max = center_y - gap_half)
    upper_segment = (x = wall_x, y_min = center_y + gap_half, y_max = height)
    return (lower_segment, upper_segment)
~~~

`src/julia/src/HelbingSocialForce.jl:271-277`, code, supports: Julia permits a swept wall crossing only when its intersection lies within the radius-adjusted doorway interval.
~~~
    crossing_x = (old_pos[1] - wall_x) * (proposed_pos[1] - wall_x) <= 0.0
    if crossing_x && abs(proposed_pos[1] - old_pos[1]) > EPS
        t = (wall_x - old_pos[1]) / (proposed_pos[1] - old_pos[1])
        y_at_wall = old_pos[2] + clamp(t, 0.0, 1.0) * (proposed_pos[2] - old_pos[2])
        if door_lower <= y_at_wall <= door_upper
            return proposed_pos
        end
~~~

`src/netlogo/helbing_social_force.nls:323-325`, code, supports: NetLogo wall force is an exponential evaluated at finite wall distance, without a singular inverse-distance term.
~~~
  let range-safe max list decay-range 0.0001
  let magnitude strength * exp ((radius - wall-distance) / range-safe)
  report list (delta-x * magnitude) (delta-y * magnitude)
~~~

`src/netlogo/helbing_social_force.nls:338-339`, code, supports: NetLogo clamps proposed positions to safe limits computed from radius and corridor dimensions.
~~~
  set next-x clamp-number proposed-x safe-x-min safe-x-max
  set next-y clamp-number proposed-y safe-y-min safe-y-max
~~~

`src/netlogo/helbing_social_force.nls:281-282`, code, supports: NetLogo applies segment forces to two continuous vertical walls around the gap.
~~~
    let lower-wall segment-force bottleneck-wall-x 0 bottleneck-wall-x gap-bottom boundary-strength boundary-range
    let upper-wall segment-force bottleneck-wall-x gap-top bottleneck-wall-x corridor-height boundary-strength boundary-range
~~~

`src/netlogo/helbing_social_force.nls:357-366`, code, supports: NetLogo admits doorway crossings and otherwise stops crossing motion at a radius-offset wall position.
~~~
    if crossed-wall? or (on-wall? and (proposed-y < gap-bottom or proposed-y > gap-top)) [
      ifelse y-at-wall > gap-bottom and y-at-wall < gap-top [
        set next-x clamp-number proposed-x safe-x-min safe-x-max
        set next-y clamp-number proposed-y safe-y-min safe-y-max
      ] [
        ifelse original-x <= wall-x [
          set next-x (wall-x - radius)
        ] [
          set next-x (wall-x + radius)
        ]
~~~

**condition 1: holds.** Julia's wall term is zero at or beyond `border_margin` and equals the finite `border_strength` at zero wall distance; its move integration calls `clamp_position_to_domain` with `state.radius`, whose x/y limits are `[radius, width-radius]` and `[radius, height-radius]`. NetLogo evaluates a finite exponential segment force and clamps the proposed move to the analogous radius-based outer bounds.

`src/julia/src/HelbingSocialForce.jl:164-174`, code, supports: The difference of opposite border terms gives a finite inward force near each outer border.
~~~
function boundary_push(distance_to_wall::Float64, margin::Float64, strength::Float64)
    if margin <= 0.0 || distance_to_wall >= margin
        return 0.0
    end
    scaled = (margin - distance_to_wall) / margin
    return strength * (exp(scaled) - 1.0) / (exp(1.0) - 1.0)
end

function compute_axis_boundary_force(pos_val::Float64, margin::Float64, limit::Float64, strength::Float64)
    return boundary_push(pos_val, margin, strength) - boundary_push(limit - pos_val, margin, strength)
end
~~~

`src/julia/src/HelbingSocialForce.jl:101-109`, code, supports: Julia hard confinement explicitly uses the individual agent radius on all four sides.
~~~
function clamp_position_to_domain(pos::SVector{2,Float64}, params::ModelParameters, radius::Float64)
    lower_x = radius
    upper_x = params.width - radius
    lower_y = radius
    upper_y = params.height - radius
    x = lower_x <= upper_x ? clamp(pos[1], lower_x, upper_x) : params.width / 2.0
    y = lower_y <= upper_y ? clamp(pos[2], lower_y, upper_y) : params.height / 2.0
    return SVector(x, y)
end
~~~

`src/julia/src/HelbingSocialForce.jl:295-301`, code, supports: The discrete Julia integration path applies outer confinement before bottleneck confinement and derives velocity from the confined displacement.
~~~
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
    proposed_pos = clamp_position_to_domain(state.pos + new_vel * dt, params, state.radius)
    if haskey(model.properties, :scenario) && model.properties[:scenario] === :bottleneck
        proposed_pos = confine_bottleneck_motion(state.pos, proposed_pos, state.radius, model)
    end
    agent.vel = as_tuple((proposed_pos - state.pos) / dt)
    move_agent!(agent, model, dt)
~~~

`src/netlogo/helbing_social_force.nls:323-325`, code, supports: NetLogo segment force has a finite exponential magnitude for the supplied finite parameters and wall distance.
~~~
  let range-safe max list decay-range 0.0001
  let magnitude strength * exp ((radius - wall-distance) / range-safe)
  report list (delta-x * magnitude) (delta-y * magnitude)
~~~

`src/netlogo/helbing_social_force.nls:328-339`, code, supports: The NetLogo move rule applies radius-aware hard outer-domain confinement.
~~~
to apply-nonpenetration
  let original-x xcor
  let original-y ycor
  let proposed-x next-x
  let proposed-y next-y
  let safe-x-min radius
  let safe-x-max corridor-width - radius
  let safe-y-min radius
  let safe-y-max corridor-height - radius

  set next-x clamp-number proposed-x safe-x-min safe-x-max
  set next-y clamp-number proposed-y safe-y-min safe-y-max
~~~

**condition 2: holds.** Julia centers a gap of `door_width / 2` on each side of `height / 2`, leaving lower and upper continuous vertical wall segments, and its crossing test uses radius-adjusted `door_lower`/`door_upper`. NetLogo similarly calls its closest-point `segment-force` routine for lower and upper wall segments and permits crossing only when the computed wall-intersection y lies strictly between `gap-bottom` and `gap-top`.

`src/julia/src/HelbingSocialForce.jl:216-229`, code, supports: Julia builds exactly two vertical wall segments separated by a centered doorway.
~~~
function compute_bottleneck_walls(model)
    props = model.properties
    if !haskey(props, :scenario) || props[:scenario] !== :bottleneck
        return nothing
    end
    wall_x = props[:wall_x]::Float64
    door_width = props[:door_width]::Float64
    height = props[:params].height
    gap_half = door_width / 2.0
    center_y = height / 2.0
    lower_segment = (x = wall_x, y_min = 0.0, y_max = center_y - gap_half)
    upper_segment = (x = wall_x, y_min = center_y + gap_half, y_max = height)
    return (lower_segment, upper_segment)
end
~~~

`src/julia/src/HelbingSocialForce.jl:254-262`, code, supports: Julia shrinks the passable doorway interval by the agent radius at both edges.
~~~
function compute_bottleneck_interval(model, agent_radius::Float64)
    props = model.properties
    wall_x = props[:wall_x]::Float64
    door_width = props[:door_width]::Float64
    height = props[:params].height
    center_y = height / 2.0
    gap_half = door_width / 2.0
    return wall_x, center_y - gap_half + agent_radius, center_y + gap_half - agent_radius
end
~~~

`src/netlogo/helbing_social_force.nls:281-284`, code, supports: NetLogo constructs bottleneck forces from two vertical continuous wall segments around the doorway.
~~~
    let lower-wall segment-force bottleneck-wall-x 0 bottleneck-wall-x gap-bottom boundary-strength boundary-range
    let upper-wall segment-force bottleneck-wall-x gap-top bottleneck-wall-x corridor-height boundary-strength boundary-range
    set fx fx + (item 0 lower-wall) + (item 0 upper-wall)
    set fy fy + (item 1 lower-wall) + (item 1 upper-wall)
~~~

`src/netlogo/helbing_social_force.nls:299-306`, code, supports: NetLogo projects onto the clamped segment parameter, so force evaluation uses the entire finite segment including its endpoints.
~~~
  if denom > 0 [
    set t (((apx * abx) + (apy * aby)) / denom)
  ]
  if t < 0 [ set t 0 ]
  if t > 1 [ set t 1 ]

  let nearest-x (ax + (t * abx))
  let nearest-y (ay + (t * aby))
~~~

`src/netlogo/helbing_social_force.nls:357-369`, code, supports: NetLogo's bottleneck rule allows passage through the doorway and blocks non-doorway crossings at a radius offset.
~~~
    if crossed-wall? or (on-wall? and (proposed-y < gap-bottom or proposed-y > gap-top)) [
      ifelse y-at-wall > gap-bottom and y-at-wall < gap-top [
        set next-x clamp-number proposed-x safe-x-min safe-x-max
        set next-y clamp-number proposed-y safe-y-min safe-y-max
      ] [
        ifelse original-x <= wall-x [
          set next-x (wall-x - radius)
        ] [
          set next-x (wall-x + radius)
        ]
        set next-y clamp-number y-at-wall safe-y-min safe-y-max
      ]
    ]
~~~

Limitations the check recorded:
- This was static inspection only; neither the Julia tests nor the pinned NetLogo 7.0.4 headless tests were run.
- The release has source tests and documentation reporting passes, but no committed numerical trajectories, penetration measurements, or NetLogo result table; the headless harness creates its table and log in a temporary directory that is deleted on exit.

Checks it suggests:
- Run the Julia and pinned NetLogo 7.0.4 test suites and preserve their outputs, including the self-tests-passed? sentinel.
- Exercise outer-boundary and bottleneck cases with several radii, large steps, and oblique approaches in both implementations, checking positions after every step rather than only final containment.
- Confirm that any claimed Julia/NetLogo comparison aligns their different scenario and parameter defaults; the release does not claim numerical parity.

## What the audit spent

54 model calls, 6964 seconds inside them, 1038135 input tokens, 77192 output tokens.
