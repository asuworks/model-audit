# Run the Helbing & Molnár (1995) social force model simulation.
#
# Usage:
#   julia --project=/app scripts/run_simulation.jl
#
# This script initializes the model with default parameters, runs it for
# a number of steps, and prints a summary of the final state.

using Pkg
Pkg.activate(joinpath(@__DIR__, ".."))

using HelbingSocialForce
using LinearAlgebra: norm
using Printf
using Agents

function print_speed_stats(model)
    speeds = [norm(a.vel) for a in Agents.allagents(model)]
    if !isempty(speeds)
        @printf("  mean speed:        %.4f\n", sum(speeds) / length(speeds))
        @printf("  min speed:         %.4f\n", minimum(speeds))
        @printf("  max speed:         %.4f\n", maximum(speeds))
    end
end

function run_corridor_demo()
    println("Corridor scenario (bidirectional flow)")
    println("-" ^ 50)

    n_agents = 40
    steps = 100
    seed = 42

    println("Configuration:")
    @printf("  agents:    %d\n", n_agents)
    @printf("  steps:     %d\n", steps)
    @printf("  seed:      %d\n", seed)
    println()

    result = run_simulation_with_data(;
        steps = steps,
        n_agents = n_agents,
        seed = seed,
        collect_interval = 10,
    )

    println("Simulation complete.")
    @printf("  final agent count: %d\n", Agents.nagents(result.model))
    @printf("  snapshots collected: %d\n", length(result.trajectories))
    println("Final speed statistics:")
    print_speed_stats(result.model)
    println()

    return result
end

function run_bottleneck_demo()
    println("Bottleneck scenario (narrow passage)")
    println("-" ^ 50)

    n_agents = 40
    steps = 100
    seed = 42

    println("Configuration:")
    @printf("  agents:    %d\n", n_agents)
    @printf("  steps:     %d\n", steps)
    @printf("  seed:      %d\n", seed)
    println()

    model = run_bottleneck_simulation(;
        steps = steps,
        n_agents = n_agents,
        seed = seed,
    )

    println("Simulation complete.")
    @printf("  final agent count: %d\n", Agents.nagents(model))
    println("Final speed statistics:")
    print_speed_stats(model)
    println()

    return model
end

function main()
    println("Helbing & Molnár (1995) Social Force Model")
    println("=" ^ 50)
    println()

    run_corridor_demo()
    run_bottleneck_demo()
end

main()
