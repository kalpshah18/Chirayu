# Chirayu finale pipeline (docs/finale/PLAN.md §5 D1).
# On Windows run GNU Make as `mingw32-make <target>`; recipes only call python and npm.
PY ?= python
FORCE ?= 0
# one run id shared by every step of a `make finale` run (tools/artifacts.py run_id)
CHIRAYU_RUN_ID ?= $(shell $(PY) -c "from tools.artifacts import run_id; print(run_id())")
export CHIRAYU_RUN_ID

.PHONY: finale test demo e2e data-check titan-aft archetypes pricer calibrate-market montecarlo \
        value-of-data tamper thermal powercap market params figures claims check onepager record web

# pricer runs after tamper/thermal/powercap: its cap dimension needs powercap.json, which uses the B6 thermal lag
finale: data-check titan-aft archetypes calibrate-market montecarlo value-of-data tamper thermal powercap \
        pricer market params figures claims
	$(PY) -m tools.run_meta

data-check:
	$(PY) -m data.check_summit --soft
	$(PY) -m data.check_supercloud --soft

titan-aft:
	$(PY) -m analysis.titan_aft
	$(PY) -m analysis.titan_condition_pricing

archetypes:
	$(PY) -m wear.archetypes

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

thermal:
	$(PY) -m eval.thermal_eval --cached-ok

powercap:
	$(PY) -m wear.powercap

pricer:
	$(PY) -m risk.pricer_artifact

market:
	$(PY) -m market.snapshot

params:
	$(PY) -m tools.params_table

figures:
	$(PY) -m tools.figures

# D3: rewrite docs/finale/claims.md from artifacts; `git diff docs/finale/claims.md` shows any drift
claims:
	$(PY) -m tools.claims

# claims ledger current + no banned claims in README, deck, script, Q&A, one-pager
check:
	$(PY) -m tools.claims --check

# F4 one-pager (needs Node + Playwright's Chromium in web/)
onepager:
	$(PY) -m tools.onepager

# F3 backup recordings and full-screen captures (needs web/dist)
record: web
	cd web && npx playwright test -c playwright.record.config.ts

test:
	$(PY) -m pytest -q
	$(PY) -m ruff check .

web:
	cd web && npm install --no-audit --no-fund && npm run build

e2e: web
	cd web && npx playwright test

demo:
	$(PY) -m tools.demo
