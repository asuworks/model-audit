FROM julia:1.12.6

ENV JULIA_PKG_PRECOMPILE_AUTO=0

WORKDIR /app

COPY src/julia/Project.toml src/julia/Manifest.toml /app/

RUN julia --project=/app --startup-file=no -e 'using Pkg; Pkg.activate("/app"); Pkg.instantiate()'

COPY src/julia/src /app/src
COPY src/julia/scripts /app/scripts
COPY src/julia/test /app/test
COPY src/julia/README.md /app/README.md

CMD ["julia", "--startup-file=no", "--project=/app", "scripts/run_simulation.jl"]
