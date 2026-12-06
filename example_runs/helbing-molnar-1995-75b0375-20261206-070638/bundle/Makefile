.PHONY: build test check clean citation julia-build julia-run julia-test netlogo-build netlogo-test

# Build both Docker images
build: julia-build netlogo-build

# Run both language test suites
test: julia-test netlogo-test

# Alias for the aggregate test target
check: test

# Remove built images
clean:
	docker compose down --rmi local

# Validate the committed CITATION.cff source of truth
citation:
	docker compose run --rm -u "$$(id -u):$$(id -g)" citation -i /app/CITATION.cff --validate

# Build the Julia Docker image
julia-build:
	docker compose build julia

# Run the Julia simulation inside Docker
julia-run:
	docker compose run --rm --no-deps julia

# Run the Julia test suite inside Docker
julia-test:
	docker compose run --rm --no-deps julia julia --project=/app --startup-file=no -e 'using Pkg; Pkg.activate("/app"); Pkg.instantiate(); Pkg.test()'

# Build the pinned NetLogo harness image
netlogo-build:
	docker compose build netlogo

# Run the headless NetLogo smoke harness inside Docker
netlogo-test:
	docker compose run --build --rm --no-deps netlogo
