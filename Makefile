# wc26-top8 — single entrypoint for refreshing data and regenerating predictions.
#
#   make update   full refresh: Elo + Kalshi + weather, then re-simulate + regenerate outputs
#   make test     run the pytest suite (tournament resolver, etc.)
#
# Each stage is an agent-owned CLI (python -m ...). The orchestrator only wires them here.
# Run from the repo root. Group stage runs June 11–27; re-run weekly during the tournament.

.PHONY: update elo kalshi weather alpha model test clean

update: elo kalshi weather alpha model
	@echo "✅ make update complete — see output/top8.md and output/bracket.png"

elo:        ## refresh martj42 results + World Football Elo (data-engineer)
	uv run python -m src.elo refresh

kalshi:     ## pull Kalshi 2026 WC market prices → team probabilities (kalshi-scout)
	uv run python -m src.kalshi pull

weather:    ## refresh Open-Meteo per-fixture/per-team weather features (weather-scout)
	uv run python -m src.weather refresh

alpha:      ## build outlier alpha signals → per-team Elo offsets (Part 2)
	uv run python -m src.alpha build

model:      ## train models, run 20k Monte Carlo, ensemble, write outputs (modeler)
	# Baseline (--no-alpha) first so the alpha-on run can render the matched
	# top-movers-vs-baseline table in top8.md; same seed isolates alpha's effect.
	uv run python -m src.model run --no-alpha
	uv run python -m src.model run
	uv run python -m src.alpha_report sensitivity

test:
	uv run pytest -q

clean:
	rm -f output/top8.md output/bracket.png
