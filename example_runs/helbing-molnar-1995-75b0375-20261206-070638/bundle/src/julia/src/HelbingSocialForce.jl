module HelbingSocialForce

using Agents
using Random
using StaticArrays
using LinearAlgebra: dot, norm

import Agents: ABM, ContinuousSpace, add_agent!, move_agent!

export Pedestrian, initialize_model, initialize_bottleneck, run_simulation, run_simulation_with_data, run_bottleneck_simulation

const ZERO_VECTOR = SVector(0.0, 0.0)
const EPS = 1e-8

struct ModelParameters
    dt::Float64
    tau::Float64
    desired_speed::Float64
    interaction_range::Float64
    repulsion_strength::Float64
    border_strength::Float64
    border_margin::Float64
    width::Float64
    height::Float64
    noise_strength::Float64
    perception_angle::Float64
    target_position::Union{Nothing,SVector{2,Float64}}
end

function ModelParameters(; dt, tau, desired_speed, interaction_range,
                           repulsion_strength, border_strength, border_margin,
                           width, height, noise_strength, perception_angle,
                           target_position)
    return ModelParameters(dt, tau, desired_speed, interaction_range,
                           repulsion_strength, border_strength, border_margin,
                           width, height, noise_strength, perception_angle,
                           target_position)
end

function default_model_parameters(; width::Float64 = 20.0, height::Float64 = 10.0,
                                  dt::Float64 = 0.05,
                                  target_position::Union{Nothing,SVector{2,Float64}} = nothing)
    return ModelParameters(
        dt = dt,
        tau = 0.5,
        desired_speed = 1.3,
        interaction_range = 1.0,
        repulsion_strength = 2.5,
        border_strength = 2.0,
        border_margin = 0.5,
        width = width,
        height = height,
        noise_strength = 0.1,
        perception_angle = 1.0,
        target_position = target_position,
    )
end

mutable struct Pedestrian <: Agents.AbstractAgent
    id::Int
    pos::NTuple{2,Float64}
    vel::NTuple{2,Float64}
    desired_velocity::NTuple{2,Float64}
    radius::Float64
end

struct PedestrianState
    id::Int
    pos::SVector{2,Float64}
    vel::SVector{2,Float64}
    desired_velocity::SVector{2,Float64}
    radius::Float64
end

as_vector(x) = SVector(x[1], x[2])
as_tuple(x::SVector{2,Float64}) = (x[1], x[2])

pedestrian_state(agent::Pedestrian) = PedestrianState(
    agent.id,
    as_vector(agent.pos),
    as_vector(agent.vel),
    as_vector(agent.desired_velocity),
    agent.radius,
)

function ordered_agents(model)
    agents = collect(Agents.allagents(model))
    sort!(agents, by = a -> a.id)
    return agents
end

function scale_desired_velocity(direction::NTuple{2,Float64}, params::ModelParameters)
    vec = as_vector(direction)
    speed = norm(vec)
    if speed <= EPS
        return ZERO_VECTOR
    end
    return (params.desired_speed / speed) * vec
end

function clamp_position_to_domain(pos::SVector{2,Float64}, params::ModelParameters, radius::Float64)
    lower_x = radius
    upper_x = params.width - radius
    lower_y = radius
    upper_y = params.height - radius
    x = lower_x <= upper_x ? clamp(pos[1], lower_x, upper_x) : params.width / 2.0
    y = lower_y <= upper_y ? clamp(pos[2], lower_y, upper_y) : params.height / 2.0
    return SVector(x, y)
end

function Pedestrian(id::Int, pos::SVector{2,Float64}, vel::SVector{2,Float64},
                    desired_velocity::SVector{2,Float64}, radius::Float64)
    return Pedestrian(id, as_tuple(pos), as_tuple(vel), as_tuple(desired_velocity), radius)
end

function clamp_speed(vel::SVector{2,Float64}, max_speed::Float64)
    speed = norm(vel)
    if speed > max_speed
        return (max_speed / speed) * vel
    end
    return vel
end

function compute_desired_force(agent::PedestrianState, params::ModelParameters)
    return (agent.desired_velocity - agent.vel) / params.tau
end

compute_desired_force(agent::Pedestrian, params::ModelParameters) = compute_desired_force(pedestrian_state(agent), params)

function perception_weight(agent::PedestrianState, other::PedestrianState, params::ModelParameters)
    vector_to_other = other.pos - agent.pos
    distance = norm(vector_to_other)
    desired_velocity = agent.desired_velocity
    desired_speed = norm(desired_velocity)
    if distance <= EPS || desired_speed <= EPS
        return 1.0
    end

    cos_phi = dot(desired_velocity, vector_to_other) / (desired_speed * distance)
    phi = acos(clamp(cos_phi, -1.0, 1.0))
    if phi <= params.perception_angle
        return 1.0
    end
    return 0.5 * (1.0 + cos_phi)^2
end

perception_weight(agent::Pedestrian, other::Pedestrian, params::ModelParameters) = perception_weight(pedestrian_state(agent), pedestrian_state(other), params)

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

compute_interaction_force(agent::Pedestrian, other::Pedestrian, params::ModelParameters) = compute_interaction_force(pedestrian_state(agent), pedestrian_state(other), params)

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

function compute_boundary_force(agent::PedestrianState, params::ModelParameters)
    fx = compute_axis_boundary_force(agent.pos[1], params.border_margin, params.width, params.border_strength)
    fy = compute_axis_boundary_force(agent.pos[2], params.border_margin, params.height, params.border_strength)
    return SVector(fx, fy)
end

compute_boundary_force(agent::Pedestrian, params::ModelParameters) = compute_boundary_force(pedestrian_state(agent), params)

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

compute_target_attraction(agent::Pedestrian, params::ModelParameters) = compute_target_attraction(pedestrian_state(agent), params)

function compute_noise_force(rng::Random.AbstractRNG, params::ModelParameters)
    return SVector(randn(rng), randn(rng)) * params.noise_strength
end

function compute_wall_repulsion(agent::PedestrianState, wall_segment, params::ModelParameters)
    nearest_point = SVector(wall_segment.x, clamp(agent.pos[2], wall_segment.y_min, wall_segment.y_max))
    diff = agent.pos - nearest_point
    dist = norm(diff)
    if dist <= EPS
        return ZERO_VECTOR
    end
    surface_distance = max(dist - agent.radius, 0.0)
    decay_length = max(params.interaction_range, EPS)
    scale = params.border_strength * exp(-surface_distance / decay_length)
    return scale * (diff / dist)
end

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

function compute_bottleneck_interval(model, agent_radius::Float64)
    props = model.properties
    wall_x = props[:wall_x]::Float64
    door_width = props[:door_width]::Float64
    height = props[:params].height
    center_y = height / 2.0
    gap_half = door_width / 2.0
    return wall_x, center_y - gap_half + agent_radius, center_y + gap_half - agent_radius
end


function confine_bottleneck_motion(old_pos::SVector{2,Float64}, proposed_pos::SVector{2,Float64}, radius::Float64, model)
    wall_x, door_lower, door_upper = compute_bottleneck_interval(model, radius)
    if abs(old_pos[1] - wall_x) <= EPS && abs(proposed_pos[1] - wall_x) <= EPS
        return SVector(proposed_pos[1], clamp(proposed_pos[2], door_lower, door_upper))
    end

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
    elseif old_pos[1] < wall_x && proposed_pos[1] > wall_x - radius && !(door_lower <= proposed_pos[2] <= door_upper)
        return SVector(min(proposed_pos[1], wall_x - radius), proposed_pos[2])
    elseif old_pos[1] > wall_x && proposed_pos[1] < wall_x + radius && !(door_lower <= proposed_pos[2] <= door_upper)
        return SVector(max(proposed_pos[1], wall_x + radius), proposed_pos[2])
    end

    return proposed_pos
end

function integrate_agent!(agent::Pedestrian, state::PedestrianState, force::SVector{2,Float64}, model)
    params = model.properties[:params]
    dt = params.dt
    new_vel = clamp_speed(state.vel + force * dt, params.desired_speed)
    proposed_pos = clamp_position_to_domain(state.pos + new_vel * dt, params, state.radius)
    if haskey(model.properties, :scenario) && model.properties[:scenario] === :bottleneck
        proposed_pos = confine_bottleneck_motion(state.pos, proposed_pos, state.radius, model)
    end
    agent.vel = as_tuple((proposed_pos - state.pos) / dt)
    move_agent!(agent, model, dt)
end

function run_steps!(model, steps::Int)
    for _ in 1:steps
        agents = ordered_agents(model)
        states = [pedestrian_state(agent) for agent in agents]
        params = model.properties[:params]
        rng = model.properties[:rng]
        forces = [compute_force(states[i], states, params, rng, model) for i in eachindex(states)]
        for (agent, state, force) in zip(agents, states, forces)
            integrate_agent!(agent, state, force, model)
        end
    end
    return nothing
end

function model_properties(actual_seed, rng, params; scenario = :corridor, extra = Pair{Symbol,Any}[])
    properties = Dict{Symbol,Any}(
        :seed => actual_seed,
        :rng => rng,
        :params => params,
        :scenario => scenario,
    )
    for (key, value) in extra
        properties[key] = value
    end
    return properties
end

function add_pedestrian!(model, pos::NTuple{2,Float64}, direction::NTuple{2,Float64};
                         radius::Float64 = 0.3, vel::NTuple{2,Float64} = (0.0, 0.0))
    params = model.properties[:params]
    scaled_desired_velocity = scale_desired_velocity(direction, params)
    return add_agent!(pos, model, vel, as_tuple(scaled_desired_velocity), radius)
end

function initialize_model(; n_agents = 40, width = 20.0, height = 10.0, dt = 0.05, seed = nothing)
    actual_seed = seed === nothing ? rand(UInt128) : seed
    rng = Random.Xoshiro(actual_seed)
    space = ContinuousSpace((width, height); periodic = false)
    params = default_model_parameters(width = width, height = height, dt = dt)
    model = ABM(Pedestrian, space; properties = model_properties(actual_seed, rng, params))

    for i in 1:n_agents
        pos = (rand(rng) * width, rand(rng) * height)
        direction = i % 2 == 0 ? (1.0, 0.0) : (-1.0, 0.0)
        add_pedestrian!(model, pos, direction)
    end

    return model
end

function initialize_bottleneck(; n_agents = 40, width = 20.0, height = 10.0, door_width = 2.0, dt = 0.05, seed = nothing)
    actual_seed = seed === nothing ? rand(UInt128) : seed
    rng = Random.Xoshiro(actual_seed)
    space = ContinuousSpace((width, height); periodic = false)
    wall_x = width / 2.0
    gap_half = door_width / 2.0
    params = default_model_parameters(width = width, height = height, dt = dt)
    properties = model_properties(
        actual_seed,
        rng,
        params;
        scenario = :bottleneck,
        extra = [
            :wall_x => wall_x,
            :door_width => door_width,
        ],
    )
    model = ABM(Pedestrian, space; properties = properties)

    half = div(n_agents, 2)
    for _ in 1:half
        pos = (rand(rng) * (wall_x - 1.0), rand(rng) * height)
        add_pedestrian!(model, pos, (1.0, 0.0))
    end
    for _ in (half + 1):n_agents
        pos = (wall_x + 1.0 + rand(rng) * (width - wall_x - 1.0), rand(rng) * height)
        add_pedestrian!(model, pos, (-1.0, 0.0))
    end

    return model
end

function run_simulation(; steps = 100, n_agents = 40, seed = nothing)
    model = initialize_model(; n_agents = n_agents, seed = seed)
    run_steps!(model, steps)
    return model
end

function collect_snapshot(model, step::Int)
    snapshot = NamedTuple{(:step, :id, :pos_x, :pos_y, :vel_x, :vel_y),
                          Tuple{Int,Int,Float64,Float64,Float64,Float64}}[]
    for agent in ordered_agents(model)
        push!(snapshot, (step = step,
                         id = agent.id,
                         pos_x = agent.pos[1],
                         pos_y = agent.pos[2],
                         vel_x = agent.vel[1],
                         vel_y = agent.vel[2]))
    end
    return snapshot
end

function run_simulation_with_data(; steps = 100, n_agents = 40, seed = nothing, collect_interval = 1)
    if collect_interval <= 0
        throw(ArgumentError("collect_interval must be positive"))
    end
    model = initialize_model(; n_agents = n_agents, seed = seed)
    actual_seed = model.properties[:seed]
    trajectories = Vector{Vector{NamedTuple}}()
    push!(trajectories, collect_snapshot(model, 0))

    steps_done = 0
    while steps_done < steps
        chunk = min(collect_interval, steps - steps_done)
        run_steps!(model, chunk)
        steps_done += chunk
        push!(trajectories, collect_snapshot(model, steps_done))
    end

    return (model = model, trajectories = trajectories, seed = actual_seed)
end

function run_bottleneck_simulation(; steps = 100, n_agents = 40, seed = nothing, kwargs...)
    model = initialize_bottleneck(; n_agents = n_agents, seed = seed, kwargs...)
    run_steps!(model, steps)
    return model
end

end
