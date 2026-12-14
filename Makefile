# Chirayu finale pipeline (docs/finale/PLAN.md §5 D1).
# On Windows run GNU Make as `mingw32-make <target>`; recipes only call python and npm.
PY ?= python
FORCE ?= 0
# one run id shared by every step of a `make finale` run (tools/artifacts.py run_id)
CHIRAYU_RUN_ID ?= $(shell $(PY) -c "from tools.artifacts import run_id; print(run_id())")
export CHIRAYU_RUN_ID

.PHONY: finale test demo e2e data-check titan-aft archetypes pricer calibrate-market montecarlo \
        value-of-data tamper params figures web

finale: data-check titan-aft archetypes pricer calibrate-market montecarlo value-of-data tamper params figures
	$(PY) -m tools.run_meta

data-check:
	$(PY) -m data.check_summit --soft
	$(PY) -m data.check_supercloud --soft

titan-aft:
	$(PY) -m analysis.titan_aft

archetypes:
	$(PY) -m wear.archetypes

pricer:
	$(PY) -m risk.pricer_artifact

calibrate-market:
	$(PY) -m risk.calibrate_market

montecarlo:
	$(PY) -m risk.montecarlo

value-of-data:
	$(PY) -m risk.value_of_data

tamper:
	$(PY) -m eval.tamper_eval --split data/reduced/summit/split.json --out artifacts/tamper/ --cached-ok --force $(FORCE)
	$(PY) -m eval.tamper_economics
	$(PY) -m wear.billing

params:
	$(PY) -m tools.params_table

figures:
	$(PY) -m tools.figures

test:
	$(PY) -m pytest -q

web:
	cd web && npm install --no-audit --no-fund && npm run build

e2e: web
	cd web && npx playwright test

demo:
	$(PY) -m tools.demo
