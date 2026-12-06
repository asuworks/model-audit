using HelbingSocialForce
const HSF = HelbingSocialForce
using Agents
using Random
using StaticArrays
using LinearAlgebra: norm
using Test

function make_pedestrian(; id::Int = 1,
                           pos = SVector(5.0, 5.0),
                           vel = SVector(1.0, 0.0),
                           desired_velocity = SVector(1.0, 0.0),
                           radius::Float64 = 0.3)
    return HSF.Pedestrian(id, pos, vel, desired_velocity, radius)
end

function make_params(; dt = 0.05,
                      tau = 0.5,
                      desired_speed = 1.3,
                      interaction_range = 1.0,
                      repulsion_strength = 2.5,
                      border_strength = 2.0,
                      border_margin = 0.5,
                      width = 20.0,
                      height = 10.0,
                      noise_strength = 0.1,
                      perception_angle = 1.0,
                      target_position = nothing)
    return HSF.ModelParameters(dt, tau, desired_speed, interaction_range,
                               repulsion_strength, border_strength, border_margin,
                               width, height, noise_strength, perception_angle,
                               target_position)
end

# =========================================================================
# Level 1: Smoke tests
# =========================================================================

@testset "S1: Model initialization" begin
    model = initialize_model(n_agents = 40, seed = 42)
    @test model isa Agents.ABM
    @test Agents.nagents(model) == 40
end

@testset "S2: Bottleneck initialization" begin
    model = initialize_bottleneck(n_agents = 40, seed = 42)
    @test model isa Agents.ABM
    @test Agents.nagents(model) == 40
    @test model.properties[:scenario] === :bottleneck
end

@testset "S3: Single step" begin
    model = run_simulation(steps = 1, n_agents = 10, seed = 42)
    @test Agents.nagents(model) == 10
end

@testset "S4: Multi-step run" begin
    model = run_simulation(steps = 100, n_agents = 20, seed = 42)
    @test Agents.nagents(model) == 20
end

@testset "S5: Data collection remainder" begin
    result = run_simulation_with_data(steps = 7, n_agents = 20,
                                      seed = 42, collect_interval = 3)
    reference = run_simulation(steps = 7, n_agents = 20, seed = 42)
    @test length(result.trajectories) == 4
    @test [snap[1].step for snap in result.trajectories] == [0, 3, 6, 7]
    final_snap = sort(result.trajectories[end], by = r -> r.id)
    final_snap_cmp = [(id = r.id, pos_x = r.pos_x, pos_y = r.pos_y,
                       vel_x = r.vel_x, vel_y = r.vel_y) for r in final_snap]
    final_ref = sort([
        (id = agent.id,
         pos_x = agent.pos[1], pos_y = agent.pos[2],
         vel_x = agent.vel[1], vel_y = agent.vel[2])
        for agent in Agents.allagents(reference)
    ], by = r -> r.id)
    @test final_snap_cmp == final_ref
    @test_throws ArgumentError run_simulation_with_data(steps = 1, n_agents = 1,
                                                         seed = 42, collect_interval = 0)
    @test_throws ArgumentError run_simulation_with_data(steps = 1, n_agents = 1,
                                                         seed = 42, collect_interval = -1)
end

@testset "S6: Deterministic seeding" begin
    result1 = run_simulation_with_data(steps = 50, n_agents = 20,
                                       seed = 12345, collect_interval = 50)
    result2 = run_simulation_with_data(steps = 50, n_agents = 20,
                                       seed = 12345, collect_interval = 50)
    snap1 = result1.trajectories[end]
    snap2 = result2.trajectories[end]
    for (a, b) in zip(snap1, snap2)
        @test a.pos_x ≈ b.pos_x atol = 1e-10
        @test a.pos_y ≈ b.pos_y atol = 1e-10
    end
end

@testset "S7: Boundary containment" begin
    model = run_simulation(steps = 100, n_agents = 30, seed = 42)
    params = model.properties[:params]
    for agent in Agents.allagents(model)
        @test agent.pos[1] ≥ agent.radius - 1e-12
        @test agent.pos[1] ≤ params.width - agent.radius + 1e-12
        @test agent.pos[2] ≥ agent.radius - 1e-12
        @test agent.pos[2] ≤ params.height - agent.radius + 1e-12
    end
end

# =========================================================================
# Level 2: Numerical sanity checks
# =========================================================================

@testset "N1: Desired force and motion match configured desired speed" begin
    model = initialize_model(n_agents = 0, seed = 42)
    params = make_params(dt = 0.1, tau = 0.5, desired_speed = 1.3,
                         interaction_range = 1.0, repulsion_strength = 0.0,
                         border_strength = 0.0, border_margin = 0.5,
                         width = 20.0, height = 10.0,
                         noise_strength = 0.0, perception_angle = 1.0,
                         target_position = nothing)
    model.properties[:params] = params
    HSF.add_pedestrian!(model, (10.0, 5.0), (1.0, 0.0); vel = (0.0, 0.0))
    agent0 = first(Agents.allagents(model))
    @test norm(SVector(agent0.vel...)) ≈ 0.0 atol = 1e-12
    expected_force = HSF.compute_desired_force(agent0, params)
    @test expected_force ≈ SVector(params.desired_speed / params.tau, 0.0) atol = 1e-12
    HSF.run_steps!(model, 1)
    agent1 = first(Agents.allagents(model))
    expected_vel = HSF.clamp_speed(SVector(0.0, 0.0) + expected_force * params.dt,
                                   params.desired_speed)
    @test SVector(agent1.vel...) ≈ expected_vel atol = 1e-12
    @test agent1.pos[1] > 10.0
    @test agent1.pos[2] ≈ 5.0 atol = 1e-12
end

@testset "N2: Repulsion direction points away from other agent" begin
    params = make_params()
    agent = make_pedestrian(pos = SVector(5.0, 5.0),
                            desired_velocity = SVector(1.0, 0.0))
    other = make_pedestrian(id = 2, pos = SVector(6.0, 5.0),
                            desired_velocity = SVector(1.0, 0.0))
    f = HSF.compute_interaction_force(agent, other, params)
    @test f[1] < 0.0
    @test abs(f[2]) < 1e-10
end

@testset "N3: Exponential surface-distance repulsion ratio" begin
    params = make_params(interaction_range = 1.0, repulsion_strength = 2.5)
    agent = make_pedestrian(pos = SVector(5.0, 5.0),
                            desired_velocity = SVector(1.0, 0.0),
                            radius = 0.3)
    near = make_pedestrian(id = 2, pos = SVector(5.5, 5.0),
                           desired_velocity = SVector(1.0, 0.0),
                           radius = 0.3)
    far = make_pedestrian(id = 3, pos = SVector(6.5, 5.0),
                          desired_velocity = SVector(1.0, 0.0),
                          radius = 0.3)
    f_near = HSF.compute_interaction_force(agent, near, params)
    f_far = HSF.compute_interaction_force(agent, far, params)
    surface_near = norm(SVector(agent.pos...) - SVector(near.pos...)) - (agent.radius + near.radius)
    surface_far = norm(SVector(agent.pos...) - SVector(far.pos...)) - (agent.radius + far.radius)
    @test norm(f_near) > norm(f_far)
    @test norm(f_far) / norm(f_near) ≈ exp(-(surface_far - surface_near) / params.interaction_range) atol = 1e-12
end

@testset "N4: Anisotropy — front repulsion stronger than behind" begin
    params = make_params(perception_angle = 1.0)
    agent = make_pedestrian(pos = SVector(5.0, 5.0),
                            desired_velocity = SVector(1.0, 0.0))
    front = make_pedestrian(id = 2, pos = SVector(6.0, 5.0),
                            desired_velocity = SVector(1.0, 0.0))
    behind = make_pedestrian(id = 3, pos = SVector(4.0, 5.0),
                             desired_velocity = SVector(1.0, 0.0))
    f_front = HSF.compute_interaction_force(agent, front, params)
    f_behind = HSF.compute_interaction_force(agent, behind, params)
    @test norm(f_front) > norm(f_behind)
end

@testset "N5: Boundary force vanishes at interior and margin" begin
    params = make_params(width = 20.0, height = 10.0,
                         border_margin = 0.5, border_strength = 2.0)
    interior = make_pedestrian(pos = SVector(10.0, 5.0))
    margin = make_pedestrian(pos = SVector(0.5, 5.0))
    @test HSF.compute_boundary_force(interior, params) ≈ SVector(0.0, 0.0) atol = 1e-12
    @test HSF.compute_boundary_force(margin, params) ≈ SVector(0.0, 0.0) atol = 1e-12
end

@testset "N6: Boundary force is finite and monotone at wall" begin
    params = make_params(width = 20.0, height = 10.0,
                         border_margin = 0.5, border_strength = 2.0)
    wall = make_pedestrian(pos = SVector(0.0, 5.0))
    half = make_pedestrian(pos = SVector(0.25, 5.0))
    f_wall = HSF.compute_boundary_force(wall, params)
    f_half = HSF.compute_boundary_force(half, params)
    @test f_wall[1] > 0.0
    @test f_half[1] > 0.0
    @test norm(f_wall) > norm(f_half)
    @test HSF.compute_boundary_force(make_pedestrian(pos = SVector(20.0, 5.0)), params)[1] < 0.0
end

@testset "N7: Noise has mean ~0 and scales with noise_strength" begin
    params = make_params(noise_strength = 1.0)
    n_samples = 10_000
    xs = Float64[]
    rng = Random.Xoshiro(12345)
    for _ in 1:n_samples
        v = HSF.compute_noise_force(rng, params)
        push!(xs, v[1])
    end
    mean_x = sum(xs) / length(xs)
    @test abs(mean_x) < 0.1
    std_x = sqrt(sum((xs .- mean_x) .^ 2) / length(xs))
    @test std_x ≈ params.noise_strength rtol = 0.1
end

@testset "N8: Speed clamping" begin
    params = make_params(desired_speed = 1.3)
    fast_vel = SVector(5.0, 0.0)
    clamped = HSF.clamp_speed(fast_vel, params.desired_speed)
    @test norm(clamped) ≤ params.desired_speed + 1e-10
    @test clamped[1] ≈ 1.3 atol = 1e-10

    slow_vel = SVector(0.5, 0.0)
    clamped_slow = HSF.clamp_speed(slow_vel, params.desired_speed)
    @test clamped_slow[1] ≈ 0.5 atol = 1e-10
    @test clamped_slow[2] ≈ 0.0 atol = 1e-10
end

# =========================================================================
# Level 3: Integration/regression tests
# =========================================================================

@testset "Q1: One-step synchronous snapshot matches run_steps!" begin
    params = make_params(dt = 0.1, desired_speed = 1.0, interaction_range = 5.0,
                         repulsion_strength = 4.0, border_strength = 0.0,
                         border_margin = 0.5, width = 20.0, height = 10.0,
                         noise_strength = 0.0, perception_angle = 1.0,
                         target_position = nothing)

    model_expected = initialize_model(n_agents = 0, seed = 7)
    model_actual = initialize_model(n_agents = 0, seed = 7)
    for model in (model_expected, model_actual)
        model.properties[:params] = params
        HSF.add_pedestrian!(model, (6.0, 5.0), (1.0, 0.0); radius = 0.3, vel = (0.0, 0.0))
        HSF.add_pedestrian!(model, (8.0, 5.0), (-1.0, 0.0); radius = 0.3, vel = (0.0, 0.0))
    end

    states = [HSF.pedestrian_state(agent) for agent in sort(collect(Agents.allagents(model_expected)), by = a -> a.id)]
    forces = [HSF.compute_force(state, states, params, model_expected.properties[:rng], model_expected) for state in states]
    expected = NamedTuple[]
    for (state, force) in zip(states, forces)
        new_vel = HSF.clamp_speed(state.vel + force * params.dt, params.desired_speed)
        new_pos = HSF.clamp_position_to_domain(state.pos + new_vel * params.dt, params, state.radius)
        push!(expected, (id = state.id, pos = new_pos, vel = (new_pos - state.pos) / params.dt))
    end

    HSF.run_steps!(model_actual, 1)
    actual = [(agent.id, SVector(agent.pos...), SVector(agent.vel...)) for agent in sort(collect(Agents.allagents(model_actual)), by = a -> a.id)]

    @test length(expected) == length(actual)
    for (exp, act) in zip(expected, actual)
        @test exp.id == act[1]
        @test exp.pos ≈ act[2] atol = 1e-12
        @test exp.vel ≈ act[3] atol = 1e-12
    end
end

@testset "Q2: Regression — radius-aware outer boundary confinement" begin
    model = initialize_model(n_agents = 0, seed = 9)
    params = make_params(dt = 0.5, desired_speed = 2.0, interaction_range = 1.0,
                         repulsion_strength = 0.0, border_strength = 0.0,
                         border_margin = 0.5, width = 20.0, height = 10.0,
                         noise_strength = 0.0, perception_angle = 1.0,
                         target_position = nothing)
    model.properties[:params] = params
    HSF.add_pedestrian!(model, (0.2, 5.0), (-1.0, 0.0); radius = 0.4, vel = (0.0, 0.0))
    HSF.run_steps!(model, 1)
    agent = first(Agents.allagents(model))
    @test agent.pos[1] ≥ agent.radius - 1e-12
    @test agent.pos[1] ≤ params.width - agent.radius + 1e-12
end

@testset "Q3: Bottleneck doorway crossing and wall blocking" begin
    model = initialize_bottleneck(n_agents = 0, seed = 11)
    model.properties[:params] = make_params(dt = 0.2, desired_speed = 2.0,
                                            interaction_range = 1.0, repulsion_strength = 0.0,
                                            border_strength = 0.0, border_margin = 0.5,
                                            width = 20.0, height = 10.0,
                                            noise_strength = 0.0, perception_angle = 1.0,
                                            target_position = nothing)
    wall_x = model.properties[:wall_x]
    height = model.properties[:params].height
    _, door_lower, door_upper = HSF.compute_bottleneck_interval(model, 0.2)

    HSF.add_pedestrian!(model, (wall_x - 2.0, height / 2.0), (1.0, 0.0); radius = 0.2, vel = (0.0, 0.0))
    HSF.add_pedestrian!(model, (wall_x + 2.0, height - 0.2), (-1.0, 0.0); radius = 0.2, vel = (0.0, 0.0))
    HSF.add_pedestrian!(model, (wall_x, height / 2.0), (0.0, 1.0); radius = 0.2, vel = (0.0, 0.0))

    HSF.run_steps!(model, 15)

    agents = Dict(agent.id => agent for agent in Agents.allagents(model))
    @test agents[1].pos[1] > wall_x
    @test agents[2].pos[1] ≥ wall_x + agents[2].radius - 1e-6
    @test agents[3].pos[1] ≈ wall_x atol = 1e-6
    @test door_lower ≤ agents[3].pos[2] ≤ door_upper
end
