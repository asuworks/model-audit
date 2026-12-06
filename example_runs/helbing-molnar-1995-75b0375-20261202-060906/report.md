# Audit of a model release, version 75b0375, omf-artifacts removed

Release: https://github.com/comses-education/helbing-molnar-1995 (version 75b0375, omf-artifacts removed)
Made by: pi 1.6.0 with read, grep, find, ls and write, in a chain of checked steps: claims found by deepseek-v4-1-flash at medium reasoning, each claim checked by kimi-k3-1-pro at medium reasoning, issues for the authors drafted by kimi-k3-1-pro at medium reasoning.
Static inspection only: nothing submitted was run.

## In short

- **Purpose, as the audit read it:** The release provides two implementations (a Julia/Agents.jl package and a native NetLogo 7.0.4 artifact) of the Helbing and Molnár (1995) Social Force Model of pedestrian dynamics, deliberately built as simplified partial replications aimed at reproducible mechanics rather than a verbatim reproduction, and intended as an explanatory tool for collective crowd dynamics rather than a predictive tool for individual trajectories.
- **Claims checked:** 3 of the 6 claims found in the documentation, chosen as the most central; evidence cited from Makefile, docker-compose.yml, src/julia/src/HelbingSocialForce.jl, src/netlogo/Dockerfile, src/netlogo/helbing_social_force.nlogox, src/netlogo/helbing_social_force.nls, src/netlogo/tests/run-headless.sh, src/netlogo/tests/self_tests.nls.
- **Status of the checked claims:** 1 apparent conflict; 1 insufficient evidence; 1 apparent support.

## Points to raise with the authors

| # | Point | Touches |
| --- | --- | --- |
| 1 | The dated NetLogo pass set is described as recorded evidence, but no table, log or success JSON is persisted—the harness deletes its table and log and only prints the JSON—and neither a source revision nor a comparable dated Julia pass reco [cut] | claim-004 |
| 2 | The documentation does not cleanly distinguish Julia-specific from repository-wide specifications: its force equation includes attractive forces, whereas NetLogo sums only desired, pedestrian, boundary and noise forces, and the Julia narrat [cut] | claim-001, claim-002 |
| 3 | The central repulsion description states exponential surface-distance decay and all-pairs evaluation but omits the prefactor and explicit surface-distance formula implemented in the two sources. | claim-002 |
| 4 | The documentation refers to implementation plans, task lists, module mapping and verification plans under omf-artifacts, but none of those referenced files exists in the release. | every result |

### 1. The dated NetLogo pass set is described as recorded evidence, but no table, log or success JSON is persisted—the harness deletes its table and log and only prints the JSON—and neither a source revision nor a comparable dated Julia pass record is supplied.

| Where | What it says |
| --- | --- |
| `README.md:77` | Pinned NetLogo 7.0.4 headless evidence is recorded from `make netlogo-test` on 2026-08-16. The documented pass set covers format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio ch [cut] |
| claim-004, support limit | Reported as a pass set only for the NetLogo artifact; the Julia suite has no comparable dated pass record, and no numbers of runs, seeds or tolerances are given. |
| claim-004, check's limitation | The release contains no persisted NetLogo table, log, or captured success JSON carrying a command, timestamp, or runtime version; the provenance and outcome of the historical run therefore remain unverified. |
| `src/netlogo/tests/run-headless.sh:8-15` | tmpdir="$(mktemp -d)" cleanup() { rm -rf "$tmpdir" } trap cleanup EXIT table_file="$tmpdir/table.csv" log_file="$tmpdir/netlogo.log" |
| `src/netlogo/tests/run-headless.sh:127` | printf '{"status":"ok","model":"%s","experiment":"%s","table_rows":%s,"self_tests_true_rows":%s,"final_self_tests_passed":"%s","final_ticks":%s,"final_count":%s}\n' \ |
| open question | Step 1 is confirmed by a second reading, with one omission noted: the documentation reports a dated headless pass set only for the NetLogo artifact; for the Julia suite it says only that verification is "Mechanics-focused" and that "emergen [cut] |
| open question | Purpose re-checked against the whole documentation: the release is a model/implementation description whose only reported outcomes are mechanics-focused test results, so the strongest finding candidate is verification evidence rather than a [cut] |
| open question | The dated NetLogo pass set (2026-08-16) is described as recorded evidence, but the documentation does not identify a log, run identifier or commit, so whether the recorded evidence corresponds to the current committed source is not establis [cut] |

- **Why it matters:** This pass set is the release's only reported outcome, so the claimed successful mechanics, determinism, confinement, bottleneck and BehaviorSpace checks cannot presently be traced to saved evidence or confidently assigned to the submitted code; the verification status of the Julia artifact is also unclear.
- **To ask:** Please preserve and release the run output with its command, NetLogo version, date, source revision, run counts, seeds and tolerances, establish whether it corresponds to the current sources, and report the Julia suite's status or clearly label the historical results as unverified.

### 2. The documentation does not cleanly distinguish Julia-specific from repository-wide specifications: its force equation includes attractive forces, whereas NetLogo sums only desired, pedestrian, boundary and noise forces, and the Julia narrative versus general README scope is not explicit.

| Where | What it says |
| --- | --- |
| `docs/mods.md:9` | The model treats pedestrians as autonomous agents subject to a set of additive forces. The total acceleration of a pedestrian is the result of three primary mechanisms: |
| `docs/mods.md:22-25` | - $\mathbf{F}_{np}$ is the repulsive force from other pedestrians $p$. - $\mathbf{F}_{nB}$ is the repulsive force from borders $B$. - $\mathbf{F}_{ni}$ is the attractive force from targets $i$. - $\xi_n$ represents stochastic fluctuations i [cut] |
| `src/julia/src/HelbingSocialForce.jl:231-252` | function compute_force(agent::PedestrianState, states::Vector{PedestrianState}, params::ModelParameters, rng::Random.AbstractRNG, model) total_force = compute_desired_force(agent, params) total_force += compute_target_attraction(agent, para [cut] |
| `src/julia/src/HelbingSocialForce.jl:27` | target_position::Union{Nothing,SVector{2,Float64}} |
| `src/netlogo/helbing_social_force.nls:191-195` | set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x) set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y) set next-vx (vx + force-x * dt) set next-vy (vy + force-y * dt) |
| open question | Scope uncertainty for the selected specifications: `docs/mods.md` is the Julia narrative documentation, while the README key features describe the repository generally, so the documentation does not state cleanly whether a given defining sp [cut] |

- **Why it matters:** As written, the defining equation does not describe both implementations, leaving readers unable to tell whether NetLogo's omission is an intentional simplification or whether the equation and other specifications are meant to apply only to Julia.
- **To ask:** Please provide an explicit per-artifact specification, qualify attraction as an optional Julia-only term or implement it in NetLogo, and correct the accompanying 'three primary mechanisms' wording that introduces four force bullets.

### 3. The central repulsion description states exponential surface-distance decay and all-pairs evaluation but omits the prefactor and explicit surface-distance formula implemented in the two sources.

| Where | What it says |
| --- | --- |
| claim-002, ambiguity | The documentation does not give the repulsion prefactor or the surface-distance formula beyond the decay law. |
| `README.md:15` | - **Pedestrian Repulsion**: Exponential surface-distance repulsion; `interaction_range` acts as the decay length, and forces are computed as all-pairs O(N²). |
| `docs/mods.md:33` | * **Interactions:** Pedestrian repulsion is evaluated all-pairs (`O(N^2)`) and decays with surface distance. No cutoff neighborhood is used. |
| `src/julia/src/HelbingSocialForce.jl:155-158` | effective_surface_distance = dist - (agent.radius + other.radius) decay_length = max(params.interaction_range, EPS) weight = perception_weight(agent, other, params) scale = params.repulsion_strength * weight * exp(-effective_surface_distanc [cut] |
| `src/netlogo/helbing_social_force.nls:251-252` | let range-safe max list pedestrian-repulsion-range 0.0001 let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe) |

- **Why it matters:** The code supports the stated decay and no-cutoff claims, but readers cannot reconstruct the central interaction force or its cross-artifact parameter correspondence from the model description alone.
- **To ask:** Please add the complete repulsion equations and a mapping between Julia's interaction_range and NetLogo's pedestrian-repulsion-range, including the perception weighting and radius subtraction.

### 4. The documentation refers to implementation plans, task lists, module mapping and verification plans under omf-artifacts, but none of those referenced files exists in the release.

| Where | What it says |
| --- | --- |
| open question | The documentation points to implementation artifacts under `<project-root>/omf-artifacts/implementation/julia/` (`plan.md`, `tasks.md`, `module-mapping.md`, `verification-plan.md`) and `<project-root>/omf-artifacts/implementation/netlogo/`, [cut] |

- **Why it matters:** The documented conceptual-model mapping and verification strategy cannot be inspected, weakening traceability between the model description, the two implementations and their tests.
- **To ask:** Please include the referenced artifacts, or update the references and place the conceptual-model mapping and verification rationale in documentation shipped with the release.

## Open questions about method

These are for your own judgement; the audit only notes that the documentation leaves them open.

- **Which artifact is the primary intended model, and what relationship or cross-check between the Julia and NetLogo implementations should be expected given that no numerical parity is claimed?**
  - open question: The documentation states that neither implementation is presented as a validated full replication and that no numerical parity between the Julia and NetLogo artifacts is claimed, but it does not say which of the two artifacts is the primary [cut]

- **Which collective phenomena, users and explanatory uses is the tool intended to serve, and how should its explanatory value be judged while lane-formation and oscillation analyses remain future validation work?**
  - open question: The documentation says the model "is intended as an **explanatory tool** for collective dynamics" but does not state which collective phenomena, user group or explanatory use the tool is meant to serve, while explicitly treating any lane-fo [cut]
  - open question: The explanatory-tool role of step 1 objective-003 is stated only as an intended use; the documentation explicitly says emergent crowd patterns are not claimed, so no assertion of achievement exists to turn into a candidate.

- **What evidence beyond reproducible mechanics would be required for a full replication, apart from demonstrating the currently unclaimed lane formation and bottleneck oscillation?**
  - open question: The documentation does not state what evidence would qualify as beyond "reproducible mechanics" - i.e. what an eventual full replication would need to demonstrate - other than naming lane formation and bottleneck oscillation as unclaimed.

- **How should the artifacts and their evidence be compared when core parameter values and the defaults used for the recorded evidence are unspecified and scenario defaults may differ unless explicitly aligned?**
  - open question: The documentation gives no numeric values for `desired_speed`, `interaction_range`, the relaxation time tau, or noise magnitude, and says parameter/scenario defaults may differ between the two artifacts unless explicitly aligned, so no cand [cut]

## What this audit did not and could not check

- **Nothing was run.** The audit cannot say that the code produces the saved results.
- **3 of the 6 claims found were not checked;** they are listed below.
- **Documentation was compared with code only where a checked claim led there.**
- **Read by no step:** .github/prompts/refactor-julia.md, .gitignore, AGENTS.md, LICENSE, citation.bib, codemeta.json, src/julia/Dockerfile, src/julia/Manifest.toml, src/julia/Project.toml.
- **Not assessed:** whether the model is scientifically sound or its assumptions reasonable.

## The model's questions and the claims checked

**objective-001** (objective, explicit): Implement the Helbing and Molnár (1995) social force model as a simplified partial replication in two artifacts - a Julia package on Agents.jl with a continuous space and pedestrian agents tracking position, velocity, desired velocity and radius, and a native NetLogo 7.0.4 model with corridor and bottleneck scenarios - covering driving, pedestrian repulsion, boundary, stochastic and optional attractive terms.

**objective-002** (objective, explicit): Make the model's mechanics reproducible and verifiable through deterministic, mechanics-focused tests - setup counts and bounds, desired force, exponential surface-distance repulsion and anisotropy, boundary forces and radius-aware confinement, deterministic stepping fingerprints, and bottleneck nonpenetration - rather than validating emergent crowd patterns.

**objective-003** (objective, explicit): Position the model as an explanatory tool for collective pedestrian dynamics rather than a high-precision predictive tool for individual trajectories.

| Claim | Answers | Statement | Status | Rows that hold | Evidence cited |
| --- | --- | --- | --- | --- | --- |
| claim-001 | objective-001 | Pedestrian motion is modeled by a nonlinear equation of motion in which the velocity change of pedestrian n equals a relaxation term toward the desired velocity with relaxation time tau, plus summed pedestrian repulsion, border repulsion, a [cut] | apparent conflict | 2 of 3 | code |
| claim-004 | objective-002 | Pinned NetLogo 7.0.4 headless evidence recorded from `make netlogo-test` on 2026-08-16 passes a set covering format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio check, boundary [cut] | insufficient evidence | 1 of 3 | code, documentation, environment files, other files |
| claim-002 | objective-001 | Pedestrian-pedestrian repulsion decays exponentially with surface distance, with `interaction_range` acting as the decay length, and interaction forces are evaluated all-pairs in O(N^2) with no cutoff neighborhood. | apparent support | 3 of 3 | code |

## Claims found but not checked

| Claim | Statement | Why not checked |
| --- | --- | --- |
| claim-003 | Outer borders exert a finite repulsive force and the discrete move step additionally applies radius-aware hard confinement to prevent out-of-domain motion, while the bottleneck scenario uses continuous wall segments with nonpenetration at t [cut] | peripheral: Boundary force plus radius-aware confinement, and bottleneck wall/doorway nonpenetration, are domain-keeping mechanics. The documentation never connects them to a crowd-dynamics explanation or to any claimed emergent outcome; they appear as [cut] |
| claim-005 | Seeded runs are reproducible, and the NetLogo self-tests include a deterministic fingerprint assertion. | redundant: Seeded reproducibility and the deterministic fingerprint are substantially represented by claim-004, whose recorded pass set explicitly includes deterministic stepping and the deterministic-fingerprint self-test. |
| claim-006 | The model assumes pedestrians react only to their immediate surroundings rather than holding a global map, that movement is a response to forces rather than conscious strategic decisions, and it omits cognitive factors, cultural differences [cut] | redundant: "Movement is treated as a response to forces rather than conscious, strategic decisions" restates the additive-force construction of claim-001, and the remaining items are a list of factors the model deliberately omits rather than a substan [cut] |

## Each claim checked

### claim-001: apparent conflict

Pedestrian motion is modeled by a nonlinear equation of motion in which the velocity change of pedestrian n equals a relaxation term toward the desired velocity with relaxation time tau, plus summed pedestrian repulsion, border repulsion, attractive forces, and a stochastic fluctuation term.

- **Why it was selected:** It is the model itself: the documentation's central purpose is to provide a partial replication of the Helbing-Molnar social force model, and the additive driving/repulsion/border/attraction/noise equation of motion is the construction every other documented mechanism and test is organised around.
- **The documentation states it at** `docs/mods.md:9`: The model treats pedestrians as autonomous agents subject to a set of additive forces. The total acceleration of a pedestrian is the result of three primary mechanisms:
- **The documentation states it at** `docs/mods.md:22-25`: - $\mathbf{F}_{np}$ is the repulsive force from other pedestrians $p$. - $\mathbf{F}_{nB}$ is the repulsive force from borders $B$. - $\mathbf{F}_{ni}$ is the attractive force from targets $i$. - $\xi_n$ represents stochastic fluctuations i [cut]
- **Ambiguity in the documentation:** The documentation calls these "three primary mechanisms" while listing four bullets including attractions.
- **Limit of the support it reports:** The equation defines the mechanism; no derivation or measured trajectory is offered in support.

The additive pedestrian-agent formulation holds in both implementations, and the Julia implementation contains the stated relaxation, repulsion, boundary, optional attraction, and noise terms. The full statement does not hold across the release because the native NetLogo implementation's velocity update has no attractive-force term; Julia also exposes one optional target position rather than a general collection of targets. Nothing was executed, so these findings concern the published source rather than reproduced dynamics.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Pedestrian motion is modeled by a nonlinear equation of motion in which the velocity change of pedestrian n equals a relaxation term toward the desired velocity with relaxation time tau, plus summed pedestrian repulsion, border repulsion, a [cut] | does not hold |
| condition 1 | pedestrians are treated as autonomous agents | holds |
| condition 2 | the terms are additive in one equation of motion | holds |

**statement: does not hold.** The Julia/Agents.jl implementation forms the stated relaxation-plus-attraction-plus-repulsion-plus-boundary-plus-noise force and advances velocity with it, although its attraction is for one optional target_position. The native NetLogo implementation instead updates velocity from desired, pedestrian, boundary, and noise forces only, so the equation including attractive forces does not describe both implementations.

`src/julia/src/HelbingSocialForce.jl:231-252`, code, contradicts: Julia's complete additive force construction, including optional attraction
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

`src/julia/src/HelbingSocialForce.jl:124-126`, code, contradicts: Julia's desired-velocity relaxation with time constant tau
~~~
function compute_desired_force(agent::PedestrianState, params::ModelParameters)
    return (agent.desired_velocity - agent.vel) / params.tau
end
~~~

`src/julia/src/HelbingSocialForce.jl:27`, code, contradicts, ambiguous place: Julia provides a single optional target position
~~~
    target_position::Union{Nothing,SVector{2,Float64}}
~~~

`src/netlogo/helbing_social_force.nls:191-195`, code, contradicts: NetLogo's velocity update omits attractive force
~~~
  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)

  set next-vx (vx + force-x * dt)
  set next-vy (vy + force-y * dt)
~~~

**condition 1: holds.** Julia defines each Pedestrian as an Agents.AbstractAgent with its own state, while NetLogo declares a pedestrian breed and computes each pedestrian's next state separately. Thus both implementations treat pedestrians as individual agents whose motion is updated from their own state and interactions.

`src/julia/src/HelbingSocialForce.jl:59-65`, code, supports: Julian pedestrian agents and their individual state
~~~
mutable struct Pedestrian <: Agents.AbstractAgent
    id::Int
    pos::NTuple{2,Float64}
    vel::NTuple{2,Float64}
    desired_velocity::NTuple{2,Float64}
    radius::Float64
end
~~~

`src/netlogo/helbing_social_force.nls:4`, code, supports: NetLogo's pedestrian agent breed
~~~
breed [ pedestrians pedestrian ]
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo computes motion separately for every pedestrian
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

**condition 2: holds.** Both implementations are additive: Julia accumulates every component into total_force before the velocity update, and NetLogo adds its four implemented components in force-x/force-y before the same form of Euler velocity update. NetLogo's smaller set of components is the statement-level discrepancy, not a failure of additivity.

`src/julia/src/HelbingSocialForce.jl:250-252`, code, supports: Julia returns the accumulated sum of force components
~~~
    total_force += compute_noise_force(rng, params)
    return total_force
end
~~~

`src/julia/src/HelbingSocialForce.jl:295`, code, supports: Julia applies the summed force in one velocity update
~~~
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
~~~

`src/netlogo/helbing_social_force.nls:191-195`, code, supports: NetLogo adds its force components in one velocity update
~~~
  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)

  set next-vx (vx + force-x * dt)
  set next-vy (vy + force-y * dt)
~~~

Limitations the check recorded:
- This was static source inspection only; no simulation or test suite was run, and no saved trajectory results were available to check the implemented dynamics.
- The inspection establishes the force terms present in the source, not their empirical adequacy or numerical reproduction of Helbing and Molnár's published trajectories.

Checks it suggests:
- Resolve the intended scope of the equation: it matches the Julia implementation's optional-attraction construction, but the release explicitly implements NetLogo without attraction.
- If the sum over multiple attractive targets is required, check or extend the API: Julia accepts a single optional target_position and NetLogo has no target-attraction input.
- Run both implementations' mechanics tests if numerical integration behavior, rather than source-level construction, must be verified.

### claim-004: insufficient evidence

Pinned NetLogo 7.0.4 headless evidence recorded from `make netlogo-test` on 2026-08-16 passes a set covering format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio check, boundary/confinement checks, swept bottleneck nonpenetration, one BehaviorSpace `go` step, and the `self-tests-passed?` sentinel.

- **Why it was selected:** It is the release's only reported outcome and the substance of the second stated objective: the documentation offers reproducible, mechanics-focused verification in place of emergent-pattern validation, and this pass set on pinned NetLogo 7.0.4 is the evidence presented for that contribution.
- **The documentation states it at** `README.md:77`: Pinned NetLogo 7.0.4 headless evidence is recorded from `make netlogo-test` on 2026-08-16. The documented pass set covers format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio ch [cut]
- **Ambiguity in the documentation:** The documentation lists covered assertions separately from the recorded pass set, so which individual checks backed each pass item is not stated.
- **Limit of the support it reports:** Reported as a pass set only for the NetLogo artifact; the Julia suite has no comparable dated pass record, and no numbers of runs, seeds or tolerances are given.

The source pins NetLogo 7.0.4 and implements the claimed mechanics tests, one-step BehaviorSpace experiment, and sentinel checks. However, no passing run output is saved in the release, and the harness deletes its temporary table and log, so neither the reported pass nor its recording via `make netlogo-test` on 2026-08-16 can be independently established.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Pinned NetLogo 7.0.4 headless evidence recorded from `make netlogo-test` on 2026-08-16 passes a set covering format load/compile, setup and mechanics assertions, deterministic stepping, the exponential surface-distance ratio check, boundary [cut] | cannot tell |
| condition 1 | pinned NetLogo 7.0.4 | holds |
| condition 2 | evidence recorded from `make netlogo-test` on 2026-08-16 | cannot tell |

**statement: cannot tell.** The self-test procedure covers the listed setup, force, exponential-ratio, boundary/confinement, deterministic-stepping, and swept-bottleneck assertions before setting the sentinel true, and the BehaviorSpace definition permits one `go` step and records that sentinel. These sources establish the test design, not a successful execution: the harness removes its table and log, and no saved passing output is present to substantiate the recorded pass set.

`src/netlogo/tests/self_tests.nls:3-22`, code, context: The mechanics-test sequence and the sentinel set only after all tests return.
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

`src/netlogo/helbing_social_force.nlogox:89-101`, code, context: A one-step BehaviorSpace experiment that runs the self-tests and records the sentinel.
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
      </metrics>
~~~

`src/netlogo/tests/run-headless.sh:8-15`, other files, context: The BehaviorSpace table and NetLogo log are temporary and deleted when the harness exits.
~~~
tmpdir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmpdir"
}
trap cleanup EXIT

table_file="$tmpdir/table.csv"
log_file="$tmpdir/netlogo.log"
~~~

**condition 1: holds.** The Docker build used by the Compose NetLogo service defaults `NETLOGO_VERSION` to 7.0.4 and supplies a fixed SHA-256 and versioned download URL, with no build-argument override in that service; the model itself also declares `NetLogo 7.0.4`. Thus the released default harness is pinned to that version and archive checksum.

`src/netlogo/Dockerfile:3-5`, environment files, supports: The default NetLogo version, archive checksum, and versioned source URL.
~~~
ARG NETLOGO_VERSION=7.0.4
ARG NETLOGO_SHA256=75636b8469ea4995ec051cfbc91e525f171be84b8f959b86bc080fbff702dfbc
ARG NETLOGO_URL=https://github.com/NetLogo/NetLogo/releases/download/v${NETLOGO_VERSION}/NetLogo-${NETLOGO_VERSION}-64.tgz
~~~

`docker-compose.yml:10-18`, environment files, supports: The Compose test service uses that Dockerfile without overriding its version argument.
~~~
  netlogo:
    build:
      context: .
      dockerfile: src/netlogo/Dockerfile
    image: helbing-social-force-netlogo:latest
    working_dir: /workspace
    volumes:
      - .:/workspace:ro
    command: ["bash", "src/netlogo/tests/run-headless.sh"]
~~~

`src/netlogo/helbing_social_force.nlogox:2`, code, supports: The native model declares the same NetLogo version.
~~~
<model version="NetLogo 7.0.4" snapToGrid="true">
~~~

**condition 2: cannot tell.** The documentation reports recording evidence with `make netlogo-test` on 2026-08-16, and the Makefile does route that target to the NetLogo Compose service. But the run script deletes its table and log and only prints a success JSON to stdout, none of which is saved here, so the files do not establish that this command actually ran or passed on that date.

`src/netlogo/tests/smoke-experiments.md:8`, documentation, context: The documentation's asserted command and recording date.
~~~
The current mechanics-focused evidence was recorded with `make netlogo-test` on 2026-08-16.
~~~

`Makefile:36-38`, other files, context: The claimed Make target invokes the NetLogo Docker Compose service.
~~~
# Run the headless NetLogo smoke harness inside Docker
netlogo-test:
	docker compose run --build --rm --no-deps netlogo
~~~

`src/netlogo/tests/run-headless.sh:127`, other files, context: The success summary is printed to stdout rather than written to a retained results file.
~~~
printf '{"status":"ok","model":"%s","experiment":"%s","table_rows":%s,"self_tests_true_rows":%s,"final_self_tests_passed":"%s","final_ticks":%s,"final_count":%s}\n' \
~~~

Limitations the check recorded:
- Nothing was executed, so the current NetLogo sources and test harness were not run or reproduced.
- The release contains no persisted NetLogo table, log, or captured success JSON carrying a command, timestamp, or runtime version; the provenance and outcome of the historical run therefore remain unverified.

Checks it suggests:
- Look for external CI or terminal records of the 2026-08-16 `make netlogo-test` invocation, including the NetLogo 7.0.4 runtime identity and success status.
- Re-run `make netlogo-test` with the pinned image and preserve stdout, the BehaviorSpace table, and the NetLogo log for comparison with the current sources.
- Confirm that the archived BehaviorSpace output has `self-tests-passed?` true, a positive final tick count consistent with one `go` step, and the restored default pedestrian count of 40.

### claim-002: apparent support

Pedestrian-pedestrian repulsion decays exponentially with surface distance, with `interaction_range` acting as the decay length, and interaction forces are evaluated all-pairs in O(N^2) with no cutoff neighborhood.

- **Why it was selected:** The exponential surface-distance repulsion is the model's distinguishing social-force mechanism and is the only force law for which the documentation reports a dedicated check in the recorded pass set (the exponential surface-distance ratio check); the all-pairs, no-cutoff choice is presented as the way this law is actually evaluated.
- **The documentation states it at** `README.md:15`: - **Pedestrian Repulsion**: Exponential surface-distance repulsion; `interaction_range` acts as the decay length, and forces are computed as all-pairs O(N²).
- **The documentation states it at** `docs/mods.md:33`: * **Interactions:** Pedestrian repulsion is evaluated all-pairs (`O(N^2)`) and decays with surface distance. No cutoff neighborhood is used.
- **Ambiguity in the documentation:** The documentation does not give the repulsion prefactor or the surface-distance formula beyond the decay law.
- **Limit of the support it reports:** Stated as a construction; the ratio check appears only in the NetLogo self-test coverage list, not in a reported outcome.

The statement and both conditions hold in the code. Julia uses exponential repulsion in center distance minus the two radii, with `interaction_range` as the decay length; NetLogo implements the same law using its equivalently purposed `pedestrian-repulsion-range`. Both implementations evaluate every other pedestrian for every focal pedestrian, with no cutoff neighborhood, yielding N(N−1) pair-force evaluations per step.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Pedestrian-pedestrian repulsion decays exponentially with surface distance, with `interaction_range` acting as the decay length, and interaction forces are evaluated all-pairs in O(N^2) with no cutoff neighborhood. | holds |
| condition 1 | all pairs of pedestrians are evaluated | holds |
| condition 2 | `interaction_range` is used as the decay length | holds |

**statement: holds.** Julia exponentiates negative surface distance divided by a decay length derived from `interaction_range`, and NetLogo uses the algebraically equivalent exponent with `pedestrian-repulsion-range`. In both implementations every focal pedestrian iterates over the complete ordered pedestrian list and skips only itself, giving N(N−1) pair-force evaluations with no distance-based cutoff.

`src/julia/src/HelbingSocialForce.jl:155-158`, code, supports: Julia exponential surface-distance law and decay length
~~~
    effective_surface_distance = dist - (agent.radius + other.radius)
    decay_length = max(params.interaction_range, EPS)
    weight = perception_weight(agent, other, params)
    scale = params.repulsion_strength * weight * exp(-effective_surface_distance / decay_length)
~~~

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: Julia evaluates all other pedestrians for every pedestrian
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/julia/src/HelbingSocialForce.jl:310`, code, supports: Julia evaluates all other pedestrians for every pedestrian
~~~
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
~~~

`src/netlogo/helbing_social_force.nls:251-252`, code, supports: NetLogo exponential surface-distance law and decay range
~~~
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo nested all-pedestrian force evaluation without a cutoff
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:170-176`, code, supports: NetLogo nested all-pedestrian force evaluation without a cutoff
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
      set pedestrian-force-x (pedestrian-force-x + item 0 pair-force)
      set pedestrian-force-y (pedestrian-force-y + item 1 pair-force)
    ]
  ]
~~~

**condition 1: holds.** Julia forms force calculations for every state and each calculation loops over all states, excluding only the focal agent; NetLogo likewise has an outer loop over all focal pedestrians and an inner loop over all neighbors except self. Neither loop filters neighbors by distance, so each step performs N(N−1) directed pair evaluations.

`src/julia/src/HelbingSocialForce.jl:86-90`, code, supports: The Julia state list contains all agents and is traversed for every focal agent
~~~
function ordered_agents(model)
    agents = collect(Agents.allagents(model))
    sort!(agents, by = a -> a.id)
    return agents
end
~~~

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: The Julia state list contains all agents and is traversed for every focal agent
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/julia/src/HelbingSocialForce.jl:310`, code, supports: The Julia state list contains all agents and is traversed for every focal agent
~~~
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo evaluates every non-self neighbor for every focal pedestrian
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:170-176`, code, supports: NetLogo evaluates every non-self neighbor for every focal pedestrian
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
      set pedestrian-force-x (pedestrian-force-x + item 0 pair-force)
      set pedestrian-force-y (pedestrian-force-y + item 1 pair-force)
    ]
  ]
~~~

**condition 2: holds.** In Julia, `decay_length = max(params.interaction_range, EPS)` is the denominator in `exp(-effective_surface_distance / decay_length)`, where surface distance is separation minus both radii. NetLogo names the corresponding control `pedestrian-repulsion-range` and divides the negative surface distance by its positive safeguarded value in the exponential.

`src/julia/src/HelbingSocialForce.jl:155-158`, code, supports: `interaction_range` directly supplies the Julia exponential decay length
~~~
    effective_surface_distance = dist - (agent.radius + other.radius)
    decay_length = max(params.interaction_range, EPS)
    weight = perception_weight(agent, other, params)
    scale = params.repulsion_strength * weight * exp(-effective_surface_distance / decay_length)
~~~

`src/netlogo/helbing_social_force.nls:251-252`, code, supports: The NetLogo range parameter plays the same decay-length role
~~~
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)
~~~

Limitations the check recorded:
- Nothing was executed, so the recorded test pass set and the current code's runtime behavior were not independently reproduced.
- The O(N^2) finding follows from the nested loop structure; the release contains no timing results establishing measured runtime scaling.

Checks it suggests:
- Run the Julia N3 exponential surface-distance ratio test and confirm it also changes appropriately when `interaction_range` is varied.
- Run the NetLogo surface-distance ratio and repulsion-decay self-tests under the pinned NetLogo version.
- If measured O(N^2) performance is important, benchmark both implementations; the static code establishes pair-evaluations count, not empirical timing.

## What the audit spent

43 model calls, 9642 seconds inside them, 642476 input tokens, 39613 output tokens.
