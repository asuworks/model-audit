# Run `make` to list the targets. Each one calls the model-audit command line through uv.

CONFIG ?= llm_config.toml
RUN ?= runs/latest

release_options = $(strip $(if $(NAME),--output "releases/$(NAME)") \
	$(if $(URL),--release-url "$(URL)") $(if $(VERSION),--release-version "$(VERSION)") \
	$(foreach path,$(EXCLUDE),--exclude "$(path)"))
folder_only = $(and $(filter https://%,$(FROM)),$(EXCLUDE)$(URL)$(VERSION))
release_dir = $(patsubst %/,%,$(if $(findstring /,$(RELEASE)),$(RELEASE),releases/$(RELEASE)))
container = $(shell uv run --quiet python -c 'from model_audit import containers; print(containers.$(1))')

.DEFAULT_GOAL := help
.PHONY: help setup release audit watch stop test

help: ## - list the targets
	@awk '/^[a-z]+:.*## / { name = $$1; sub(/:.*/, "", name); text = $$0; sub(/^[^#]*## /, "", text); cut = index(text, " - "); usage = cut ? substr(text, 1, cut - 1) : ""; about = cut ? substr(text, cut + 3) : substr(text, 3); printf "  make %s\n      %s\n", name (usage == "" ? "" : " " usage), about }' $(MAKEFILE_LIST)

setup: ## - install the tool, build pi's image, pull the forwarder's, make .env
	uv sync
	docker build -t $(call container,PI_IMAGE) image
	docker pull $(call container,FORWARDER_IMAGE)
	@test -f .env || { cp .env.example .env && echo "Now put your ASU key into .env"; }

release: ## FROM=<CoMSES url | folder> [NAME=<name>] [EXCLUDE=<paths>] [URL=<url> VERSION=<version>] - a release in releases/; URL and VERSION for a folder that is not a git checkout
	@test -n "$(FROM)" || { echo "usage: make release FROM=<CoMSES url | folder> [NAME=<name>] [EXCLUDE=<paths>] [URL=<url> VERSION=<version>]"; exit 2; }
	@test -z "$(folder_only)" || { echo "EXCLUDE, URL and VERSION work with a folder or git checkout, not a CoMSES URL"; exit 2; }
	uv run model-audit $(if $(filter https://%,$(FROM)),download,prepare) "$(FROM)" $(release_options)

audit: ## RELEASE=<name | path> [CONFIG=<file>] - start an audit, then follow it
	@test -n "$(RELEASE)" || { echo "usage: make audit RELEASE=<name | path> [CONFIG=<file>]"; exit 2; }
	@run=runs/$(notdir $(release_dir))-$$(date -u +%Y%m%d-%H%M%S) && \
		uv run model-audit audit --background --release "$(release_dir)" --run "$$run" --config "$(CONFIG)" && \
		ln -sfn "$${run#runs/}" runs/latest && \
		uv run model-audit watch --run "$$run"

watch: ## [RUN=<folder>] - follow the newest audit until it ends
	uv run model-audit watch --run "$(RUN)"

stop: ## [RUN=<folder>] - stop the newest audit and close its agent sessions
	uv run model-audit stop --run "$(RUN)"

test: ## - lint, types, and every test, the container tests included
	uv run ruff check
	uv run ruff format --check
	uv run pyright
	MODEL_AUDIT_PI_IMAGE=$$(docker image inspect $(call container,PI_IMAGE) --format '{{.Id}}') \
	MODEL_AUDIT_FORWARDER_IMAGE=$$(docker image inspect $(call container,FORWARDER_IMAGE) --format '{{.Id}}') \
		uv run pytest
