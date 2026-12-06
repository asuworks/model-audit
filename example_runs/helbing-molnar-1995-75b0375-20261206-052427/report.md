# Audit of a model release, version 75b0375

Release: https://github.com/comses-education/helbing-molnar-1995 (version 75b0375)
Excluded from the release when it was made, so not seen by the audit: `omf-artifacts`.
Made by: pi 1.6.0 with read, grep, find, ls and write, in a chain of checked steps: claims found by deepseek-v4-1-flash at medium reasoning, each claim checked by kimi-k3-1-pro at medium reasoning, issues for the authors drafted by kimi-k3-1-pro at medium reasoning.
Static inspection only: nothing submitted was run.

## In short

- **Purpose, as the audit read it:** The release provides simplified partial replications, in Julia and in native NetLogo 7.0.4, of the Helbing and Molnár (1995) Social Force Model of pedestrian dynamics, aimed at reproducible mechanics (desired-velocity driving, pedestrian repulsion, boundary, and stochastic forces) rather than a verbatim or validated full reproduction; the model is presented as an explanatory tool for collective crowd dynamics rather than a high-precision predictor of individual trajectories.
- **Claims checked:** 5 of the 8 claims found in the documentation, chosen as the most central; evidence cited from Makefile, src/julia/src/HelbingSocialForce.jl, src/julia/test/runtests.jl, src/netlogo/Dockerfile, src/netlogo/helbing_social_force.nlogox, src/netlogo/helbing_social_force.nls, src/netlogo/tests/run-headless.sh, src/netlogo/tests/self_tests.nls.
- **Status of the checked claims:** 2 apparent conflict; 3 apparent support.

## Points to raise with the authors

| # | Point | Touches |
| --- | --- | --- |
| 1 | The recorded NetLogo verification is neither accurately traced to the harness nor independently corroborated: `smoke-experiments.md` reports `setup-defaults` followed by `setup` and a passing run on 2026-08-16, but the BehaviorSpace experim [cut] | claim-005, claim-006, claim-002 |
| 2 | The documentation is inconsistent about attraction and overgeneralizes the five-term equation: `docs/mods.md` includes target attraction, whereas the NetLogo documentation says there is no optional attraction term and its code sums only des [cut] | claim-001 |
| 3 | The documentation repeatedly cites plans, tasks, module mappings, and a verification plan under `omf-artifacts/implementation/julia/` and `omf-artifacts/implementation/netlogo/`, but no such directory is present in the release. | claim-005 |
| 4 | The model description leaves key mechanics under-specified: it does not give the driving relaxation-time value or the noise term's functional form and parameters, and it does not document the repulsion prefactor or numerical scale. | claim-001, claim-002 |
| 5 | The evidence described as “swept bottleneck nonpenetration” is not specified: the documentation lists test names but gives no sweep procedure, parameter ranges, individual outcomes, or failure cases, and no retained output establishes the s [cut] | claim-006 |

### 1. The recorded NetLogo verification is neither accurately traced to the harness nor independently corroborated: `smoke-experiments.md` reports `setup-defaults` followed by `setup` and a passing run on 2026-08-16, but the BehaviorSpace experiment uses `set-default-parameters` and `setup` and never invokes `setup-defaults`, while `run-headless.sh` deletes its temporary log and table on exit.

| Where | What it says |
| --- | --- |
| `src/netlogo/tests/smoke-experiments.md:11-14` | - Native `.nlogox` loads and compiles under NetLogo 7.0.4. - `setup-defaults` followed by `setup` succeeds. - `run-self-tests` passes and leaves `self-tests-passed? = true`. - One BehaviorSpace `go` step succeeds with the sentinel metric in [cut] |
| `src/netlogo/tests/smoke-experiments.md:8` | The current mechanics-focused evidence was recorded with `make netlogo-test` on 2026-08-16. |
| `src/netlogo/helbing_social_force.nlogox:89-101` | <experiment name="helbing-social-force-self-tests" repetitions="1" sequentialRunOrder="true" runMetricsEveryStep="true" timeLimit="1"> <setup>set-default-parameters setup set self-tests-passed? false run-self-tests set-default-parameters se [cut] |
| `src/netlogo/helbing_social_force.nlogox:17` | Use `setup-defaults` for the convenient GUI initialization. For external callers or BehaviorSpace, set parameters first, then call `setup`, then `go`. |
| `src/netlogo/tests/run-headless.sh:8-12` | tmpdir="$(mktemp -d)" cleanup() { rm -rf "$tmpdir" } trap cleanup EXIT |
| `src/netlogo/tests/run-headless.sh:32-37` | if ! "$NETLOGO_CONSOLE" --headless \ --model "$MODEL_FILE" \ --experiment "helbing-social-force-self-tests" \ --table "$table_file" \ --threads 1 \ >"$log_file" 2>&1; then |
| `src/netlogo/tests/run-headless.sh:14-15` | table_file="$tmpdir/table.csv" log_file="$tmpdir/netlogo.log" |
| claim-005, check's limitation | The release contains no preserved NetLogo log, BehaviorSpace table, JSON success line, or timestamped run artifact; the harness writes these only to a temporary directory and removes that directory on exit. |
| claim-006, check's limitation | The release contains no retained raw BehaviorSpace table/log or Julia test output; the documented pass summary cannot independently confirm individual bottleneck outcomes. |

- **Why it matters:** The loading, compilation, self-test pass, sentinel, and one-step `go` claims therefore rest only on a summary rather than saved results. The absence of retained outputs also limits the reported mechanics and bottleneck verification evidence.
- **To ask:** Correct the documented procedure and preserve or supply the exact command output, NetLogo log, BehaviorSpace table, per-test results, and run metadata, or qualify the claims as uncorroborated historical reports.

### 2. The documentation is inconsistent about attraction and overgeneralizes the five-term equation: `docs/mods.md` includes target attraction, whereas the NetLogo documentation says there is no optional attraction term and its code sums only desired, pedestrian, boundary, and noise forces, while Julia alone implements optional target attraction.

| Where | What it says |
| --- | --- |
| `docs/mods.md:19` | $$\frac{d \mathbf{v}_n}{d t} = \frac{\mathbf{v}_n^0 \mathbf{e}_n - \mathbf{v}_n}{\tau} + \sum_p \mathbf{F}_{np} + \sum_B \mathbf{F}_{nB} + \sum_i \mathbf{F}_{ni} + \xi_n$$ |
| `docs/mods.md:22-25` | - $\mathbf{F}_{np}$ is the repulsive force from other pedestrians $p$. - $\mathbf{F}_{nB}$ is the repulsive force from borders $B$. - $\mathbf{F}_{ni}$ is the attractive force from targets $i$. - $\xi_n$ represents stochastic fluctuations i [cut] |
| `src/julia/src/HelbingSocialForce.jl:231-252` | function compute_force(agent::PedestrianState, states::Vector{PedestrianState}, params::ModelParameters, rng::Random.AbstractRNG, model) total_force = compute_desired_force(agent, params) total_force += compute_target_attraction(agent, para [cut] |
| `src/julia/src/HelbingSocialForce.jl:184-195` | function compute_target_attraction(agent::PedestrianState, params::ModelParameters) if params.target_position === nothing return ZERO_VECTOR end target_diff = params.target_position - agent.pos dist_to_target = norm(target_diff) if dist_to_ [cut] |
| `src/netlogo/helbing_social_force.nls:191-195` | set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x) set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y) set next-vx (vx + force-x * dt) set next-vy (vy + force-y * dt) |
| `src/netlogo/tests/smoke-experiments.md:48` | - No optional attraction term. |
| open question | The documentation disagrees with itself on attractive forces: the conceptual framework and the equation of motion include an attraction term, while the root README limitation list and the NetLogo README scope section both say there is "no o [cut] |

- **Why it matters:** The stated equation of motion does not describe the NetLogo implementation, and the release's own documentation disagrees about whether attraction exists. Readers consequently cannot determine which force model each artifact is intended to replicate.
- **To ask:** Revise the equation and scope statements to identify the mechanisms supplied by each implementation, or align the implementations and documentation.

### 3. The documentation repeatedly cites plans, tasks, module mappings, and a verification plan under `omf-artifacts/implementation/julia/` and `omf-artifacts/implementation/netlogo/`, but no such directory is present in the release.

| Where | What it says |
| --- | --- |
| open question | The documentation repeatedly cites implementation artifacts under `omf-artifacts/implementation/julia/` and `omf-artifacts/implementation/netlogo/` (plan, tasks, module mapping, verification plan), but no such directory exists in this relea [cut] |
| open question | The verification evidence the selected claims rest on is a recorded run under a pinned containerised NetLogo 7.0.4; the referenced implementation artifacts under `omf-artifacts/` are absent from this release, so neither the verification pla [cut] |

- **Why it matters:** The documented traceability and verification strategy cannot be inspected, further limiting assessment of the evidence behind the recorded pass set.
- **To ask:** Include the referenced artifacts in the release or replace the citations with accessible, self-contained traceability and verification documentation.

### 4. The model description leaves key mechanics under-specified: it does not give the driving relaxation-time value or the noise term's functional form and parameters, and it does not document the repulsion prefactor or numerical scale.

| Where | What it says |
| --- | --- |
| claim-001, ambiguity | The documentation gives the terms of the equation of motion but not the functional form or parameter values of the driving relaxation time or of the noise term. |
| claim-002, ambiguity | `docs/mods.md` writes the complexity as (`O(N^2)`) and `src/julia/README.md` as (O(N²)); the prefactor and the numeric scale of the repulsion are not documented. |

- **Why it matters:** The equation and prose alone do not fully specify the driving, stochastic, and repulsion mechanisms, limiting independent reproduction and comparison of the two implementations from the model description.
- **To ask:** Add the missing functional forms, parameter definitions, and values or defaults needed to reconstruct each documented force term.

### 5. The evidence described as “swept bottleneck nonpenetration” is not specified: the documentation lists test names but gives no sweep procedure, parameter ranges, individual outcomes, or failure cases, and no retained output establishes the sweep's coverage.

| Where | What it says |
| --- | --- |
| claim-006, ambiguity | The documentation does not describe the doorway width parameter bounds or what "swept bottleneck nonpenetration" sweeps over. |
| claim-006, support limit | Support is a listing of self-test names (left/right passage, blocked diagonal tunneling, centreline vertical entry, high-speed passage) and the README's phrase "swept bottleneck nonpenetration"; no individual outcomes, sweep ranges or failu [cut] |
| claim-006, check's limitation | The release contains no retained raw BehaviorSpace table/log or Julia test output; the documented pass summary cannot independently confirm individual bottleneck outcomes. |
| claim-006, check's limitation | Static inspection does not establish nonpenetration for every possible state or parameter combination beyond the implemented branches and source test cases. |
| open question | The "swept bottleneck nonpenetration" evidence is named in the README and the smoke-experiment notes but neither the sweep procedure nor any individual self-test output is reported, so the strength of that evidence cannot be read from the d [cut] |

- **Why it matters:** Static inspection supports the implemented wall and doorway branches, but it does not establish nonpenetration across the implied sweep or arbitrary states and parameter combinations. The strength and scope of this bottleneck evidence therefore cannot be determined.
- **To ask:** Document the swept variables, ranges, tested cases, and individual results with retained output, or narrow the evidence claim to the specifically implemented tests.

## Open questions about method

These are for your own judgement; the audit only notes that the documentation leaves them open.

- **Should the release be evaluated as two independent simplified partial replications or against a canonical implementation, and is qualitative or numerical agreement between Julia and NetLogo an intended objective despite differing defaults and the absence of a parity claim?**
  - open question: The documentation does not say which of the two implementations (Julia or NetLogo) is the reference or canonical one, or whether agreement between them is an intended objective; it only notes that defaults "may differ from Julia unless expl [cut]
  - open question: The documentation says both that the repository holds a Julia implementation and a native NetLogo artifact and, in `docs/mods.md`, that "This Julia implementation is a simplified partial replication of the 1995 model"; whether the replicati [cut]
  - open question: Scope uncertainty: the documentation describes two artifacts (a Julia package at version 0.1.0 and a NetLogo harness at version 0.2.0) and states that defaults "may differ from Julia unless explicitly aligned" and that there is no numerical [cut]

- **Are lane formation and bottleneck oscillation intended eventual targets, and what evidence would distinguish successful explanatory reproduction from mechanics-only self-tests?**
  - open question: The documentation treats lane formation and bottleneck oscillation as outside the current tests ("Any future lane-formation or oscillation analysis should be treated as separate validation work") without saying whether reproducing those eme [cut]
  - claim-008, support limit: The assumptions are asserted; the documentation offers no test or analysis of what their omission costs, and states that the current tests "do not establish emergent crowd patterns".

- **Is calibration to empirical pedestrian data or quantitative predictive accuracy outside the project entirely, and if so what validation standard should support its intended explanatory use?**
  - open question: The documentation does not state whether calibration to empirical pedestrian data, or quantitative predictive accuracy, is any part of the intended objective; it only says the model is "intended as an **explanatory tool** for collective dyn [cut]
  - `docs/mods.md:43`: Consequently, the model is intended as an **explanatory tool** for collective dynamics rather than a high-precision predictive tool for individual trajectories.
  - claim-008, ambiguity: The documentation does not say how the omissions are expected to limit the model's explanatory range, only that the result is explanatory rather than predictive.

- **Is all-pairs exponentially decaying repulsion with no distance cutoff an acceptable operationalization of “local perception” and “immediate surroundings”, and how should that choice affect interpretation of collective dynamics?**
  - `docs/mods.md:38-40`: - **Local Perception:** Pedestrians react to their immediate surroundings rather than possessing a global map of the environment. - **Automaticity:** Movement is treated as a response to "forces" rather than a series of conscious, strategic [cut]
  - claim-008, check: condition 1: holds. Both implementations model pedestrians as reactive agents: Julia computes an angular perception weight and exponentially distance-decaying repulsion from current relative position, while NetLogo does the same with its fr [cut]
  - `docs/mods.md:12`: * **Repulsive Social Forces:** Pedestrian–pedestrian repulsion decays exponentially with surface distance. `interaction_range` is the decay length, and the implementation evaluates all pairs (`O(N^2)`) rather than using a cutoff neighborhoo [cut]
  - `src/julia/src/HelbingSocialForce.jl:235-240`: for other in states if other.id == agent.id continue end total_force += compute_interaction_force(agent, other, params) end
  - `src/netlogo/helbing_social_force.nls:170-172`: foreach ordered-pedestrians [ neighbor-pedestrian -> if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [ let pair-force pedestrian-repulsion-vector self neighbor-pedestrian

## What this audit did not and could not check

- **Nothing was run.** The audit cannot say that the code produces the saved results.
- **3 of the 8 claims found were not checked;** they are listed below.
- **Documentation was compared with code only where a checked claim led there.**
- **Read by no step:** .github/prompts/refactor-julia.md, .gitignore, AGENTS.md, CITATION.cff, LICENSE, citation.bib, codemeta.json, src/julia/Dockerfile, src/julia/Manifest.toml, src/julia/Project.toml.
- **Not assessed:** whether the model is scientifically sound or its assumptions reasonable.

## The model's questions and the claims checked

**objective-001** (objective, explicit): Provide working implementations of the social force model's additive mechanisms — desired-velocity driving force, exponential pedestrian repulsion, finite boundary forces, stochastic noise, and speed clamping — as simplified partial replications rather than verbatim reproductions of the 1995 publication.

**objective-002** (objective, explicit): Establish reproducible, mechanics-focused verification evidence for the implementations — deterministic seeded runs plus headless self-tests of force mechanics, exponential surface-distance repulsion, anisotropy, boundary/confinement behavior, and swept bottleneck nonpenetration under a pinned NetLogo 7.0.4 environment.

**objective-003** (objective, explicit): Cast the model as an explanatory tool for collective pedestrian dynamics under local perception and automatic force-response assumptions, rather than as a high-precision predictor of individual trajectories.

| Claim | Answers | Statement | Status | Rows that hold | Evidence cited |
| --- | --- | --- | --- | --- | --- |
| claim-001 | objective-001 | Each pedestrian's motion is specified as an additive sum of a relaxation of its velocity toward a desired velocity, repulsion from other pedestrians, repulsion from borders, attraction from targets, and stochastic fluctuations. | apparent conflict | 2 of 3 | code, documentation |
| claim-005 | objective-002 | In the recorded headless run under NetLogo 7.0.4, the native `.nlogox` loads and compiles, `setup-defaults` followed by `setup` succeeds, `run-self-tests` passes and leaves `self-tests-passed? = true`, and a single BehaviorSpace `go` step s [cut] | apparent conflict | 1 of 3 | code, documentation, environment files, other files |
| claim-008 | objective-003 | Pedestrians are modelled as reacting to their immediate surroundings and responding automatically to forces, with complex cognitive factors, cultural differences in personal space and detailed route-planning omitted. | apparent support | 3 of 3 | code |
| claim-002 | objective-001 | Pedestrian–pedestrian repulsion decays exponentially with the surface distance between pedestrians, `interaction_range` acts as the decay length, and the interaction is evaluated for all pairs (`O(N^2)`) with no cutoff neighborhood. | apparent support | 3 of 3 | code |
| claim-006 | objective-002 | The bottleneck scenario uses continuous wall segments with nonpenetration at the doorway and walls. | apparent support | 3 of 3 | code |

## Claims found but not checked

| Claim | Statement | Why not checked |
| --- | --- | --- |
| claim-003 | Boundary handling combines a finite repulsive force from the outer borders with a radius-aware hard confinement applied in the discrete move step, so that out-of-domain motion is prevented. | peripheral: The border-repulsion element is already contained in the additive structure of claim-001, and the distinctive part — radius-aware hard confinement in the discrete move step — is documented as a numerical safeguard "to keep agents inside the [cut] |
| claim-004 | Seeded runs of the Julia implementation are reproducible. | budget: Seeded reproducibility of the Julia runs is a genuine documented methodological property that would need revision if false, but it is asserted once, without any reported seed or replication evidence, and it ranks below the specification, sc [cut] |
| claim-007 | The conceptual and mathematical formulation includes optional attractions toward specific targets or social groups, which can pull pedestrians away from their primary path. | peripheral: The attraction term is optional in the formulation and is explicitly listed as absent from the implementations in both limitation lists, so the documented contribution does not depend on it; the documentation's self-contradiction is recorde [cut] |
- Missed by extraction, named at selection: In the recorded NetLogo 7.0.4 headless run, the desired-force check passes, with the test starting from zero velocity before the agent's velocity matches its desired velocity.

## Each claim checked

### claim-001: apparent conflict

Each pedestrian's motion is specified as an additive sum of a relaxation of its velocity toward a desired velocity, repulsion from other pedestrians, repulsion from borders, attraction from targets, and stochastic fluctuations.

- **Why it was selected:** It is the model's defining construction: the documentation describes the whole repository as an implementation of a model in which pedestrian motion is the sum of driving, repulsive, boundary and stochastic terms, so this additive structure is the thing being replicated in both languages.
- **The documentation states it at** `docs/mods.md:19`: $$\frac{d \mathbf{v}_n}{d t} = \frac{\mathbf{v}_n^0 \mathbf{e}_n - \mathbf{v}_n}{\tau} + \sum_p \mathbf{F}_{np} + \sum_B \mathbf{F}_{nB} + \sum_i \mathbf{F}_{ni} + \xi_n$$
- **The documentation states it at** `docs/mods.md:22-25`: - $\mathbf{F}_{np}$ is the repulsive force from other pedestrians $p$. - $\mathbf{F}_{nB}$ is the repulsive force from borders $B$. - $\mathbf{F}_{ni}$ is the attractive force from targets $i$. - $\xi_n$ represents stochastic fluctuations i [cut]
- **The documentation states it at** `docs/mods.md:11`: * **Desired Velocity (Driving Force):** Every pedestrian has a desired speed `desired_speed`; the implementation initializes desired velocity from the configured direction and clamps motion to that maximum speed.
- **Ambiguity in the documentation:** The documentation gives the terms of the equation of motion but not the functional form or parameter values of the driving relaxation time or of the noise term.
- **Limit of the support it reports:** The equation defines the mechanism; no analysis or experiment is offered to show that the additive structure produces any particular pedestrian behaviour.

Julia implements the stated additive specification and uses Agents.jl ContinuousSpace; its target attraction is optional and is zero when target_position is nothing. NetLogo also updates continuous coordinates and adds its force terms, but its total force contains only desired, pedestrian, boundary, and noise terms, with no target attraction. Both stated conditions hold, but the statement as written does not hold across both implementations.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Each pedestrian's motion is specified as an additive sum of a relaxation of its velocity toward a desired velocity, repulsion from other pedestrians, repulsion from borders, attraction from targets, and stochastic fluctuations. | does not hold |
| condition 1 | pedestrian motion in continuous space | holds |
| condition 2 | additive force terms | holds |

**statement: does not hold.** Julia adds desired relaxation, optional target attraction, other-pedestrian repulsion, borders/walls, and noise in compute_force, then uses that force to update velocity. NetLogo instead defines its total as desired + pedestrian + boundary + noise only, so it has no target-attraction term and the five-term statement does not hold for that implementation.

`src/julia/src/HelbingSocialForce.jl:231-252`, code, contradicts: Julia accumulates all five documented mechanism types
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

`src/julia/src/HelbingSocialForce.jl:184-195`, code, contradicts: Julia target attraction is optional and points toward the configured target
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

`src/julia/src/HelbingSocialForce.jl:295`, code, contradicts: Julia applies the accumulated force to velocity
~~~
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
~~~

`src/netlogo/helbing_social_force.nls:191-195`, code, contradicts: NetLogo velocity uses only four force categories, with no attraction component
~~~
  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)

  set next-vx (vx + force-x * dt)
  set next-vy (vy + force-y * dt)
~~~

`src/netlogo/tests/smoke-experiments.md:48`, documentation, context: The NetLogo test documentation explicitly records the attraction omission
~~~
- No optional attraction term.
~~~

**condition 1: holds.** Julia constructs a nonperiodic two-dimensional ContinuousSpace, while NetLogo advances xcor/ycor by velocity times dt and commits the resulting next-x/next-y with setxy; neither implementation restricts pedestrian motion to discrete cells.

`src/julia/src/HelbingSocialForce.jl:341`, code, supports: Julia uses a nonperiodic continuous two-dimensional space
~~~
    space = ContinuousSpace((width, height); periodic = false)
~~~

`src/netlogo/helbing_social_force.nls:201-209`, code, supports: NetLogo updates continuous agent coordinates from the computed velocities
~~~
  set next-x (xcor + next-vx * dt)
  set next-y (ycor + next-vy * dt)
  apply-nonpenetration
end

to commit-next-state
  set vx next-vx
  set vy next-vy
  setxy next-x next-y
~~~

**condition 2: holds.** Julia uses += to accumulate the mechanisms into total_force, and NetLogo uses arithmetic + to form force-x and force-y. NetLogo's absent attraction changes which terms are present, but the terms it does implement are combined additively.

`src/julia/src/HelbingSocialForce.jl:232-242`, code, supports: Julia adds the desired, attraction, pedestrian, and boundary contributions
~~~
    total_force = compute_desired_force(agent, params)
    total_force += compute_target_attraction(agent, params)

    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end

    total_force += compute_boundary_force(agent, params)
~~~

`src/julia/src/HelbingSocialForce.jl:250-251`, code, supports: Julia also adds stochastic noise to the accumulated force
~~~
    total_force += compute_noise_force(rng, params)
    return total_force
~~~

`src/netlogo/helbing_social_force.nls:191-192`, code, supports: NetLogo combines every implemented force component additively
~~~
  set force-x (desired-force-x + pedestrian-force-x + boundary-force-x + noise-force-x)
  set force-y (desired-force-y + pedestrian-force-y + boundary-force-y + noise-force-y)
~~~

Limitations the check recorded:
- This was static inspection only: neither implementation nor its self-tests was run, and no trajectories were reproduced.
- The release contains test source and reports of earlier test runs, but no saved numerical trajectories that independently corroborate the force calculations.

Checks it suggests:
- Confirm whether the statement is intended to cover the NetLogo peer; if it is, reconcile the missing target-attraction term with the documentation.
- For Julia, check the configured-target path as well as the default path, because the public initializers leave target_position at nothing.
- If dynamic evidence is required, run focused single-agent force tests in both implementations rather than relying only on the documented test reports.

### claim-005: apparent conflict

In the recorded headless run under NetLogo 7.0.4, the native `.nlogox` loads and compiles, `setup-defaults` followed by `setup` succeeds, `run-self-tests` passes and leaves `self-tests-passed? = true`, and a single BehaviorSpace `go` step succeeds.

- **Why it was selected:** The release's stated methodological contribution is reproducible mechanics-focused verification under a pinned environment, and this pass set is the concrete evidence the documentation offers for that contribution; it is what the repository's "validation" section reports.
- **The documentation states it at** `src/netlogo/tests/smoke-experiments.md:11-14`: - Native `.nlogox` loads and compiles under NetLogo 7.0.4. - `setup-defaults` followed by `setup` succeeds. - `run-self-tests` passes and leaves `self-tests-passed? = true`. - One BehaviorSpace `go` step succeeds with the sentinel metric in [cut]
- **The documentation states it at** `src/netlogo/tests/smoke-experiments.md:8`: The current mechanics-focused evidence was recorded with `make netlogo-test` on 2026-08-16.
- **Ambiguity in the documentation:** The documentation reports the pass set as a whole and does not give per-test results, timings or the exact command output.
- **Limit of the support it reports:** The evidence is a recorded run under a pinned environment, not a validation of the model's behaviour: the documentation says "it is not a validated full replication or a Julia-parity claim."
- **Limit of the support it reports:** The desired-force detail (starting from zero velocity before matching desired velocity) is reported as part of the same list but is not quantified.

The NetLogo 7.0.4 pin is supported by both the build file and the native model metadata. The statement's exact headless sequence is contradicted by the BehaviorSpace definition: it calls `set-default-parameters` and `setup`, not `setup-defaults` followed by `setup`. The self-tests and one-step `go` are configured, but the harness deletes its temporary outputs and no saved run log or table is supplied, so the reported pass outcomes and the 2026-08-16 recording remain unverified.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | In the recorded headless run under NetLogo 7.0.4, the native `.nlogox` loads and compiles, `setup-defaults` followed by `setup` succeeds, `run-self-tests` passes and leaves `self-tests-passed? = true`, and a single BehaviorSpace `go` step s [cut] | does not hold |
| condition 1 | pinned NetLogo 7.0.4 | holds |
| condition 2 | mechanics-focused headless run recorded on 2026-08-16 | cannot tell |

**statement: does not hold.** The checked BehaviorSpace experiment uses `set-default-parameters` then `setup`, runs the self-tests, and repeats those two setup commands; it never invokes `setup-defaults`, which the model identifies as GUI initialization. Its one-step `go` and sentinel metric are configured and the self-test procedure sets the sentinel true after its assertions, but no preserved output establishes that the recorded run actually loaded, compiled, or passed.

`src/netlogo/helbing_social_force.nlogox:89-101`, code, contradicts: actual one-step BehaviorSpace command sequence and metrics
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

`src/netlogo/helbing_social_force.nlogox:17`, code, contradicts: the model distinguishes GUI setup-defaults from BehaviorSpace setup
~~~
Use `setup-defaults` for the convenient GUI initialization. For external callers or BehaviorSpace, set parameters first, then call `setup`, then `go`.
~~~

`src/netlogo/tests/self_tests.nls:3-22`, code, contradicts: configured mechanics assertions and sentinel assignment, not a saved result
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

`src/netlogo/tests/run-headless.sh:8-12`, other files, contradicts: run outputs in the temporary directory are removed on exit
~~~
tmpdir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmpdir"
}
trap cleanup EXIT
~~~

**condition 1: holds.** The NetLogo image defaults to version 7.0.4 and verifies a fixed SHA-256 for that download, while the native model metadata also declares NetLogo 7.0.4; the `make netlogo-test` path supplies no version override.

`src/netlogo/Dockerfile:3-5`, environment files, supports: default NetLogo version and fixed archive checksum
~~~
ARG NETLOGO_VERSION=7.0.4
ARG NETLOGO_SHA256=75636b8469ea4995ec051cfbc91e525f171be84b8f959b86bc080fbff702dfbc
ARG NETLOGO_URL=https://github.com/NetLogo/NetLogo/releases/download/v${NETLOGO_VERSION}/NetLogo-${NETLOGO_VERSION}-64.tgz
~~~

`src/netlogo/helbing_social_force.nlogox:2`, code, supports: native model format version
~~~
<model version="NetLogo 7.0.4" snapToGrid="true">
~~~

`Makefile:37-38`, other files, supports: test target supplies no NetLogo version override
~~~
netlogo-test:
	docker compose run --build --rm --no-deps netlogo
~~~

**condition 2: cannot tell.** The source defines a headless mechanics-focused harness and the documentation reports recording it on 2026-08-16, but that date and the occurrence of the run have no saved-result corroboration. The temporary table and log are deleted on exit, so the files cannot independently establish the historical recording date.

`src/netlogo/tests/smoke-experiments.md:8`, documentation, context: documentation's unsupported-by-artifacts recording date
~~~
The current mechanics-focused evidence was recorded with `make netlogo-test` on 2026-08-16.
~~~

`src/netlogo/tests/run-headless.sh:32-37`, other files, context: headless invocation of the self-test experiment
~~~
if ! "$NETLOGO_CONSOLE" --headless \
  --model "$MODEL_FILE" \
  --experiment "helbing-social-force-self-tests" \
  --table "$table_file" \
  --threads 1 \
  >"$log_file" 2>&1; then
~~~

`src/netlogo/tests/run-headless.sh:14-15`, other files, context: the only table and log paths are temporary files
~~~
table_file="$tmpdir/table.csv"
log_file="$tmpdir/netlogo.log"
~~~

Limitations the check recorded:
- Nothing was executed, so native loading/compilation, setup, the self-tests, and the BehaviorSpace step were not reproduced.
- The release contains no preserved NetLogo log, BehaviorSpace table, JSON success line, or timestamped run artifact; the harness writes these only to a temporary directory and removes that directory on exit.
- Static source inspection can establish the configured commands and checks, but not that the historical run completed without a NetLogo error.

Checks it suggests:
- Re-run `make netlogo-test` with the pinned NetLogo 7.0.4 image and preserve the console JSON, NetLogo log, and BehaviorSpace CSV together with a trustworthy timestamp.
- Reconcile the documentation with the experiment: either exercise `setup-defaults` followed by `setup` explicitly or describe the actual `set-default-parameters`/`setup` sequence.
- In the preserved output, verify successful model compilation, a final `self-tests-passed?` value of true, positive final ticks after the one-step experiment, and restoration of the default pedestrian count of 40.

### claim-008: apparent support

Pedestrians are modelled as reacting to their immediate surroundings and responding automatically to forces, with complex cognitive factors, cultural differences in personal space and detailed route-planning omitted.

- **Why it was selected:** For a model description the abstracting assumptions are what justify the model's advertised role: the documentation derives the "explanatory tool" status of the model directly from local perception, automatic force-response and the omission of cognitive, cultural and route-planning factors.
- **The documentation states it at** `docs/mods.md:38-40`: - **Local Perception:** Pedestrians react to their immediate surroundings rather than possessing a global map of the environment. - **Automaticity:** Movement is treated as a response to "forces" rather than a series of conscious, strategic [cut]
- **The documentation states it at** `docs/mods.md:43`: Consequently, the model is intended as an **explanatory tool** for collective dynamics rather than a high-precision predictive tool for individual trajectories.
- **Ambiguity in the documentation:** The documentation does not say how the omissions are expected to limit the model's explanatory range, only that the result is explanatory rather than predictive.
- **Limit of the support it reports:** The assumptions are asserted; the documentation offers no test or analysis of what their omission costs, and states that the current tests "do not establish emergent crowd patterns".

Both implementations implement pedestrians through mechanical state and automatic force-based updates: desired-velocity relaxation, distance-decaying pedestrian repulsion, boundaries, and noise, with optional direct point attraction in Julia. Neither implementation contains cognitive, cultural-personal-space, or detailed route-planning mechanisms. “Immediate surroundings” denotes reactive, distance-decaying interactions rather than a hard spatial cutoff, because both implementations loop over all pedestrian pairs.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Pedestrians are modelled as reacting to their immediate surroundings and responding automatically to forces, with complex cognitive factors, cultural differences in personal space and detailed route-planning omitted. | holds |
| condition 1 | modelled pedestrians | holds |
| condition 2 | omission of cognitive, cultural and route-planning factors | holds |

**statement: holds.** In Julia, each pedestrian update sums desired-velocity, optional point-target, pedestrian-repulsion, boundary, wall, and noise forces before integration. NetLogo likewise sums desired, pedestrian, boundary, and noise forces and advances velocity with them; both therefore model automatic force responses rather than explicit conscious decisions.

`src/julia/src/HelbingSocialForce.jl:231-252`, code, supports: Julia’s automatic additive-force update and all-pairs pedestrian interaction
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

`src/netlogo/helbing_social_force.nls:178-195`, code, supports: NetLogo’s additive forces and mechanical velocity update
~~~
  let boundary-force boundary-force-vector
  set boundary-force-x item 0 boundary-force
  set boundary-force-y item 1 boundary-force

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

  set next-vx (vx + force-x * dt)
  set next-vy (vy + force-y * dt)
~~~

**condition 1: holds.** Both implementations model pedestrians as reactive agents: Julia computes an angular perception weight and exponentially distance-decaying repulsion from current relative position, while NetLogo does the same with its frontness/perception weight. Their desired-force and all-pairs update code supplies the remaining automatic surroundings-and-force response, although “immediate” does not mean a finite interaction cutoff.

`src/julia/src/HelbingSocialForce.jl:149-160`, code, supports: Julia pedestrian repulsion reacts to relative position with angular weighting and exponential distance decay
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

`src/netlogo/helbing_social_force.nls:245-254`, code, supports: NetLogo’s current-position, anisotropic, distance-decaying pedestrian repulsion
~~~
  let to-other-x (- delta-x)
  let to-other-y (- delta-y)
  let frontness (((to-other-x / separation) * dir-x) + ((to-other-y / separation) * dir-y))
  set frontness max list -1 min list 1 frontness
  let backweight max list 0 min list 1 pedestrian-anisotropy
  let perception-weight (backweight + ((1 - backweight) * ((frontness + 1) / 2)))
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)

  report list ((delta-x / separation) * magnitude) ((delta-y / separation) * magnitude)
~~~

`src/netlogo/helbing_social_force.nls:170-176`, code, supports: NetLogo evaluates every other pedestrian rather than applying a local cutoff
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
      set pedestrian-force-x (pedestrian-force-x + item 0 pair-force)
      set pedestrian-force-y (pedestrian-force-y + item 1 pair-force)
    ]
  ]
~~~

**condition 2: holds.** The complete pedestrian state declarations in both implementations contain identifiers, kinematics, desired velocity, radius, and—in NetLogo—force and next-step scratch values, but no cognitive, cultural, map, route, or plan representation. Julia’s additional target mechanism is only direct attraction toward one supplied point, and NetLogo assigns fixed desired velocity components at creation; neither constitutes detailed route-planning.

`src/julia/src/HelbingSocialForce.jl:59-65`, code, supports: Julia’s complete pedestrian state is mechanical
~~~
mutable struct Pedestrian <: Agents.AbstractAgent
    id::Int
    pos::NTuple{2,Float64}
    vel::NTuple{2,Float64}
    desired_velocity::NTuple{2,Float64}
    radius::Float64
end
~~~

`src/netlogo/helbing_social_force.nls:31-53`, code, supports: NetLogo’s pedestrian variables contain no cognitive, cultural, map, route, or plan state
~~~
pedestrians-own [
  pedestrian-id
  vx
  vy
  next-vx
  next-vy
  desired-vx
  desired-vy
  radius
  direction-label
  force-x
  force-y
  desired-force-x
  desired-force-y
  pedestrian-force-x
  pedestrian-force-y
  boundary-force-x
  boundary-force-y
  noise-force-x
  noise-force-y
  next-x
  next-y
]
~~~

`src/julia/src/HelbingSocialForce.jl:184-195`, code, supports: Julia’s optional target behavior is direct point attraction, not route search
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

Limitations the check recorded:
- Nothing was run, so this inspection establishes the mechanisms present in the published code, not their runtime behavior or psychological fidelity.
- The release contains no saved trajectory results bearing on this architectural claim, and it provides no empirical analysis of what the stated omissions cost.

Checks it suggests:
- When interpreting “immediate surroundings,” account for the all-pairs interaction loops: locality comes from exponential distance decay and angular weighting, not a neighborhood cutoff.
- Distinguish Julia’s optional direct point attraction and both implementations’ fixed desired velocities from detailed route-planning; neither performs route search or strategic replanning.

### claim-002: apparent support

Pedestrian–pedestrian repulsion decays exponentially with the surface distance between pedestrians, `interaction_range` acts as the decay length, and the interaction is evaluated for all pairs (`O(N^2)`) with no cutoff neighborhood.

- **Why it was selected:** Exponential surface-distance repulsion with `interaction_range` as decay length is the pedestrian-interaction mechanism the release advertises and the one mechanism for which it documents a specific quantitative check (the exponential surface-distance ratio), so it carries a central part of the replication claim.
- **The documentation states it at** `docs/mods.md:12`: * **Repulsive Social Forces:** Pedestrian–pedestrian repulsion decays exponentially with surface distance. `interaction_range` is the decay length, and the implementation evaluates all pairs (`O(N^2)`) rather than using a cutoff neighborhoo [cut]
- **The documentation states it at** `src/julia/README.md:49`: Repulsion is exponential in surface distance, with `interaction_range` acting as the decay length. Pedestrian interaction forces are computed all-pairs (O(N²)), not via a cutoff neighborhood.
- **Ambiguity in the documentation:** `docs/mods.md` writes the complexity as (`O(N^2)`) and `src/julia/README.md` as (O(N²)); the prefactor and the numeric scale of the repulsion are not documented.
- **Ambiguity in the documentation:** The documentation states that the all-pairs algorithm "is not intended as a performance claim", so the evaluation scheme is not presented as an efficiency result.
- **Limit of the support it reports:** The exponential decay is stated as a specification; the only presented evidence is the listing of a self-test named "exponential surface-distance ratio", whose outputs are not reported.

The statement and both conditions hold in each implementation. Julia uses exp(-effective_surface_distance / decay_length), with decay_length taken from interaction_range, and NetLogo uses the algebraically equivalent exponent with pedestrian-repulsion-range; both loop over every other pedestrian for every focal pedestrian without a distance cutoff. No saved numerical force outputs or timing results are included, so the findings come from static code inspection rather than reproduced runs.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | Pedestrian–pedestrian repulsion decays exponentially with the surface distance between pedestrians, `interaction_range` acts as the decay length, and the interaction is evaluated for all pairs (`O(N^2)`) with no cutoff neighborhood. | holds |
| condition 1 | exponential decay with surface distance | holds |
| condition 2 | all-pairs evaluation without a cutoff neighborhood | holds |

**statement: holds.** Julia evaluates repulsion with interaction_range as the exponential decay length and visits every other state for each agent; NetLogo uses the equivalent surface-distance exponent with pedestrian-repulsion-range and the same full-list evaluation. Neither implementation applies a cutoff, giving O(N^2) directed pair evaluations per step.

`src/julia/src/HelbingSocialForce.jl:155-158`, code, supports: Julia exponential surface-distance repulsion and interaction_range decay length
~~~
    effective_surface_distance = dist - (agent.radius + other.radius)
    decay_length = max(params.interaction_range, EPS)
    weight = perception_weight(agent, other, params)
    scale = params.repulsion_strength * weight * exp(-effective_surface_distance / decay_length)
~~~

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: Julia evaluates all other states for every focal agent
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/julia/src/HelbingSocialForce.jl:310`, code, supports: Julia evaluates all other states for every focal agent
~~~
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
~~~

`src/netlogo/helbing_social_force.nls:251-252`, code, supports: NetLogo exponential surface-distance repulsion and range parameter
~~~
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo iterates the full pedestrian list for every focal pedestrian
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:170-172`, code, supports: NetLogo iterates the full pedestrian list for every focal pedestrian
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
~~~

**condition 1: holds.** For noncoincident pairs, Julia subtracts both radii from center separation and uses exp(-surface_distance / max(interaction_range, EPS)); NetLogo's exponent (r_focal + r_neighbor - separation) / range-safe is algebraically the same form. Each implementation also has a test asserting the corresponding exponential ratio, although no test output is saved.

`src/julia/src/HelbingSocialForce.jl:155-158`, code, supports: Julia implements exponential decay in center distance minus the two radii
~~~
    effective_surface_distance = dist - (agent.radius + other.radius)
    decay_length = max(params.interaction_range, EPS)
    weight = perception_weight(agent, other, params)
    scale = params.repulsion_strength * weight * exp(-effective_surface_distance / decay_length)
~~~

`src/netlogo/helbing_social_force.nls:251-252`, code, supports: NetLogo implements the equivalent negative surface-distance exponential
~~~
  let range-safe max list pedestrian-repulsion-range 0.0001
  let magnitude pedestrian-repulsion-strength * perception-weight * exp ((([radius] of focal-pedestrian) + [radius] of neighbor-pedestrian - separation) / range-safe)
~~~

`src/julia/test/runtests.jl:162`, code, supports: Julia test encodes the exponential ratio using interaction_range
~~~
    @test norm(f_far) / norm(f_near) ≈ exp(-(surface_far - surface_near) / params.interaction_range) atol = 1e-12
~~~

`src/netlogo/tests/self_tests.nls:141`, code, supports: NetLogo self-test encodes an exponential surface-distance ratio check
~~~
  assert-close (mag-1 / mag-2) exp 1 0.000001 "Exponential surface-distance ratio mismatch"
~~~

**condition 2: holds.** Julia calls compute_force for every state and its inner loop computes interaction force for every state with a different id; NetLogo likewise computes next state for every focal pedestrian while iterating every other entry in ordered-pedestrians. The only exclusions are self-pairs, not distance-selected neighbors, so there is no cutoff neighborhood and the per-step work is O(N^2).

`src/julia/src/HelbingSocialForce.jl:235-240`, code, supports: Julia has N-1 pair visits inside an N-agent force evaluation
~~~
    for other in states
        if other.id == agent.id
            continue
        end
        total_force += compute_interaction_force(agent, other, params)
    end
~~~

`src/julia/src/HelbingSocialForce.jl:310`, code, supports: Julia has N-1 pair visits inside an N-agent force evaluation
~~~
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
~~~

`src/netlogo/helbing_social_force.nls:153-155`, code, supports: NetLogo has a full-list pair loop inside a full-list focal-agent loop
~~~
  foreach ordered-pedestrians [ focal-pedestrian ->
    ask focal-pedestrian [ compute-next-state ordered-pedestrians ]
  ]
~~~

`src/netlogo/helbing_social_force.nls:170-176`, code, supports: NetLogo has a full-list pair loop inside a full-list focal-agent loop
~~~
  foreach ordered-pedestrians [ neighbor-pedestrian ->
    if [pedestrian-id] of neighbor-pedestrian != pedestrian-id [
      let pair-force pedestrian-repulsion-vector self neighbor-pedestrian
      set pedestrian-force-x (pedestrian-force-x + item 0 pair-force)
      set pedestrian-force-y (pedestrian-force-y + item 1 pair-force)
    ]
  ]
~~~

Limitations the check recorded:
- Nothing was executed, so the Julia tests and NetLogo self-tests were not independently reproduced and no saved numerical force outputs were available to inspect.
- The O(N^2) characterization is inferred from the nested per-agent/full-agent-list loops; there are no saved runtime measurements establishing empirical scaling.

Checks it suggests:
- Confirm that any external test logs correspond to the bundled Julia and NetLogo source versions.
- If runtime complexity matters, benchmark growing pedestrian counts; the release supplies code structure, not performance measurements.

### claim-006: apparent support

The bottleneck scenario uses continuous wall segments with nonpenetration at the doorway and walls.

- **Why it was selected:** The bottleneck scenario with doorway/wall nonpenetration is the only scenario-level behaviour the documentation names in its lists of implemented features and verified items ("swept bottleneck nonpenetration"), so it carries the release's demonstration that confinement holds in a crowd-relevant geometry.
- **The documentation states it at** `docs/mods.md:34`: * **Bottleneck geometry:** The bottleneck scenario uses continuous wall segments and nonpenetration at the doorway/walls.
- **Ambiguity in the documentation:** The documentation does not describe the doorway width parameter bounds or what "swept bottleneck nonpenetration" sweeps over.
- **Limit of the support it reports:** Support is a listing of self-test names (left/right passage, blocked diagonal tunneling, centreline vertical entry, high-speed passage) and the README's phrase "swept bottleneck nonpenetration"; no individual outcomes, sweep ranges or failure cases are reported.

The statement and both conditions hold in the source for both implementations. Julia and NetLogo each represent the bottleneck as two continuous vertical wall segments around a doorway and apply crossing-aware confinement that permits doorway passage while blocking wall penetration; no numerical results are involved. Execution and independently retained per-test outcomes remain unverified.

| Row | What it says | Finding |
| --- | --- | --- |
| statement | The bottleneck scenario uses continuous wall segments with nonpenetration at the doorway and walls. | holds |
| condition 1 | bottleneck scenario | holds |
| condition 2 | doorway and wall geometry | holds |

**statement: holds.** Julia constructs lower and upper wall segments and calls bottleneck confinement during integration: a crossing is allowed when its interpolated height is inside the radius-adjusted doorway, otherwise it is stopped at wall_x ± radius. NetLogo likewise constructs two wall segments and calls apply-nonpenetration for each proposed move, allowing a crossing strictly inside the gap and otherwise returning the pedestrian to the appropriate side.

`src/julia/src/HelbingSocialForce.jl:226-228`, code, supports: continuous Julia wall segments below and above the doorway
~~~
    lower_segment = (x = wall_x, y_min = 0.0, y_max = center_y - gap_half)
    upper_segment = (x = wall_x, y_min = center_y + gap_half, y_max = height)
    return (lower_segment, upper_segment)
~~~

`src/julia/src/HelbingSocialForce.jl:271-282`, code, supports: Julia doorway crossing and wall-blocking rule
~~~
    crossing_x = (old_pos[1] - wall_x) * (proposed_pos[1] - wall_x) <= 0.0
    if crossing_x && abs(proposed_pos[1] - old_pos[1]) > EPS
        t = (wall_x - old_pos[1]) / (proposed_pos[1] - old_pos[1])
        y_at_wall = old_pos[2] + clamp(t, 0.0, 1.0) * (proposed_pos[2] - old_pos[2])
        if door_lower <= y_at_wall <= door_upper
            return proposed_pos
        end
        if old_pos[1] < wall_x
            return SVector(min(proposed_pos[1], wall_x - radius), proposed_pos[2])
        elseif old_pos[1] > wall_x
            return SVector(max(proposed_pos[1], wall_x + radius), proposed_pos[2])
        end
~~~

`src/netlogo/helbing_social_force.nls:281-284`, code, supports: NetLogo forces from the two continuous bottleneck wall segments
~~~
    let lower-wall segment-force bottleneck-wall-x 0 bottleneck-wall-x gap-bottom boundary-strength boundary-range
    let upper-wall segment-force bottleneck-wall-x gap-top bottleneck-wall-x corridor-height boundary-strength boundary-range
    set fx fx + (item 0 lower-wall) + (item 0 upper-wall)
    set fy fy + (item 1 lower-wall) + (item 1 upper-wall)
~~~

`src/netlogo/helbing_social_force.nls:201-203`, code, supports: NetLogo applies doorway-versus-wall confinement to every proposed move
~~~
  set next-x (xcor + next-vx * dt)
  set next-y (ycor + next-vy * dt)
  apply-nonpenetration
~~~

`src/netlogo/helbing_social_force.nls:357-369`, code, supports: NetLogo applies doorway-versus-wall confinement to every proposed move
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

**condition 1: holds.** A bottleneck scenario is explicitly implemented in both languages. Julia initializes scenario = :bottleneck with wall_x and door_width properties, while NetLogo accepts scenario = "bottleneck" and initializes opposing pedestrian groups on the two sides of bottleneck-wall-x.

`src/julia/src/HelbingSocialForce.jl:365-369`, code, supports: Julia bottleneck scenario and geometry properties
~~~
        scenario = :bottleneck,
        extra = [
            :wall_x => wall_x,
            :door_width => door_width,
        ],
~~~

`src/netlogo/helbing_social_force.nls:119-124`, code, supports: NetLogo bottleneck setup on both sides of the wall
~~~
  if scenario = "bottleneck" [
    let east-x-max max list x-min (bottleneck-wall-x - pedestrian-radius)
    let west-x-min min list (corridor-width - pedestrian-radius) (bottleneck-wall-x + pedestrian-radius)
    create-pedestrian-group east-count "eastbound" blue desired-speed 0 x-min east-x-max y-min y-max 90
    create-pedestrian-group west-count "westbound" red (- desired-speed) 0 west-x-min (corridor-width - pedestrian-radius) y-min y-max 270
  ]
~~~

**condition 2: holds.** Both implementations define the doorway as a central gap between lower and upper vertical segments. Julia derives the two segments from door_width and height; NetLogo passes gap-bottom and gap-top as the respective endpoints of the lower and upper segments.

`src/julia/src/HelbingSocialForce.jl:224-228`, code, supports: Julia doorway and wall geometry
~~~
    gap_half = door_width / 2.0
    center_y = height / 2.0
    lower_segment = (x = wall_x, y_min = 0.0, y_max = center_y - gap_half)
    upper_segment = (x = wall_x, y_min = center_y + gap_half, y_max = height)
    return (lower_segment, upper_segment)
~~~

`src/netlogo/helbing_social_force.nls:278-282`, code, supports: NetLogo doorway endpoints and adjoining wall segments
~~~
    let gap-bounds bottleneck-gap-bounds
    let gap-bottom item 0 gap-bounds
    let gap-top item 1 gap-bounds
    let lower-wall segment-force bottleneck-wall-x 0 bottleneck-wall-x gap-bottom boundary-strength boundary-range
    let upper-wall segment-force bottleneck-wall-x gap-top bottleneck-wall-x corridor-height boundary-strength boundary-range
~~~

Limitations the check recorded:
- Nothing was run, so the source implementations and their assertions were not dynamically verified.
- The release contains no retained raw BehaviorSpace table/log or Julia test output; the documented pass summary cannot independently confirm individual bottleneck outcomes.
- Static inspection does not establish nonpenetration for every possible state or parameter combination beyond the implemented branches and source test cases.

Checks it suggests:
- Run the Julia Q3 bottleneck test and the pinned NetLogo 7.0.4 self-tests from the current source, retaining their raw outputs.
- Confirm doorway passage and blocked wall crossing in both implementations, including diagonal and high-speed moves.
- Probe additional radii, doorway widths, and approaches near the doorway endpoints for confinement edge cases.

## What the audit spent

46 model calls, 3984 seconds inside them, 897954 input tokens, 58192 output tokens.
