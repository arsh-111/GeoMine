# Thin wrapper over the documented Docker commands (README.md). Windows without make: run the commands directly.
RUN := docker run --rm -v "$(CURDIR):/app" geomine-pipeline
.PHONY: image all test eval up down
image: ; docker build --target pipeline -t geomine-pipeline .
all: image ; $(RUN) python scripts/run_all.py              # step 1: raw downloads -> artefacts + reports
test: ; $(RUN) pytest -q && $(RUN) ruff check src scripts tests eval
eval: ; $(RUN) python eval/run_eval.py --provider deterministic
up: ; docker compose up --build                            # step 2: API + UI (UI_PORT=8081 if 8080 is taken)
down: ; docker compose down
