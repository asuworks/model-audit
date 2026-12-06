# Narrative Documentation: Social Force Model for Pedestrian Dynamics

## 1. Model Purpose and Scope
The **Social Force Model for Pedestrian Dynamics** is a microscopic agent-based model that represents pedestrian motion as the sum of driving, repulsive, boundary, and stochastic terms.

This Julia implementation is a simplified partial replication of the 1995 model. The current tests verify mechanics and integration behavior, not emergent lane formation or bottleneck oscillation.

## 2. Conceptual Framework
The model treats pedestrians as autonomous agents subject to a set of additive forces. The total acceleration of a pedestrian is the result of three primary mechanisms:

*   **Desired Velocity (Driving Force):** Every pedestrian has a desired speed `desired_speed`; the implementation initializes desired velocity from the configured direction and clamps motion to that maximum speed.
*   **Repulsive Social Forces:** Pedestrian–pedestrian repulsion decays exponentially with surface distance. `interaction_range` is the decay length, and the implementation evaluates all pairs (`O(N^2)`) rather than using a cutoff neighborhood.
*   **Boundary Handling:** Outer borders produce a finite repulsive force, and the discrete move step applies radius-aware hard confinement to prevent out-of-domain motion.
*   **Attractive Forces:** Optionally, the model accounts for attractions toward specific targets or social groups, which can pull pedestrians away from their primary path.

## 3. Mathematical Specification
The motion of each pedestrian $n$ is governed by a nonlinear equation of motion:

$$\frac{d \mathbf{v}_n}{d t} = \frac{\mathbf{v}_n^0 \mathbf{e}_n - \mathbf{v}_n}{\tau} + \sum_p \mathbf{F}_{np} + \sum_B \mathbf{F}_{nB} + \sum_i \mathbf{F}_{ni} + \xi_n$$

Where:
- $\mathbf{F}_{np}$ is the repulsive force from other pedestrians $p$.
- $\mathbf{F}_{nB}$ is the repulsive force from borders $B$.
- $\mathbf{F}_{ni}$ is the attractive force from targets $i$.
- $\xi_n$ represents stochastic fluctuations in movement.

## 4. Implementation Details
The model is packaged as `HelbingSocialForce` in **Julia** using the **Agents.jl** framework. Seeded runs are reproducible, but the current all-pairs interaction algorithm is not intended as a performance claim.

*   **Environment:** A `ContinuousSpace` is used to represent the physical area, allowing for precise coordinate-based movement.
*   **Agent State:** Each `Pedestrian` agent tracks its position, current velocity, desired velocity, and physical radius.
*   **Update Loop:** The model advances synchronously through the public run APIs and the internal `run_steps!` helper. Snapshot data collection is also synchronous; if the requested step count leaves a remainder, the final snapshot records it.
*   **Interactions:** Pedestrian repulsion is evaluated all-pairs (`O(N^2)`) and decays with surface distance. No cutoff neighborhood is used.
*   **Bottleneck geometry:** The bottleneck scenario uses continuous wall segments and nonpenetration at the doorway/walls.

## 5. Assumptions and Limitations
The model operates under several key assumptions:
- **Local Perception:** Pedestrians react to their immediate surroundings rather than possessing a global map of the environment.
- **Automaticity:** Movement is treated as a response to "forces" rather than a series of conscious, strategic decisions.
- **Simplification:** The model omits complex cognitive factors, cultural differences in personal space, and detailed route-planning.
- **Verification scope:** Current tests check package loading, force mechanics, snapshot stepping, and boundary/nonpenetration behavior; they do not establish emergent crowd patterns.

Consequently, the model is intended as an **explanatory tool** for collective dynamics rather than a high-precision predictive tool for individual trajectories.

## 6. Emergent Outcomes
Emergent crowd patterns are not claimed here. Any future lane-formation or oscillation analysis should be treated as separate validation work.
