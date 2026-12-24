# Run `make all` to go from nothing to tested tables.
DBT = uv run dbt
DBT_FLAGS = --project-dir transform --profiles-dir transform

.PHONY: all download load build test explore tune evaluate experiments guidance agent-data investigate

all: download load build

download:  ## Fetch the three HI-Small files from Kaggle
	uv run python scripts/download_data.py

load:  ## Copy the files into DuckDB, unchanged
	uv run python scripts/load_raw.py

build:  ## Build the dbt tables and run the data quality tests
	$(DBT) build $(DBT_FLAGS)

test:  ## Check the Python code
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q

explore:  ## Re-run the data exploration notebook
	uv run jupyter nbconvert --to notebook --execute --inplace notebooks/01_data_exploration.ipynb

tune:  ## Find settings for the risk model on the validation days
	uv run python scripts/tune_risk_model.py

evaluate:  ## Score the test period (only once, see docs/risk_model_test_plan.md)
	uv run python scripts/evaluate_risk_model.py

experiments:  ## Browse all training runs in MLflow
	uv run mlflow ui --backend-store-uri sqlite:///data/mlflow.db

guidance:  ## Start the search database and load FINTRAC's indicators (needs Docker and Ollama)
	docker compose up -d --wait
	ollama pull bge-m3
	uv run python scripts/load_guidance.py
	uv run python scripts/evaluate_guidance_search.py

agent-data:  ## Learn from closed cases and create the agent's own database, without labels
	uv run python scripts/learn_from_closed_cases.py
	uv run python scripts/export_agent_data.py

investigate:  ## Investigate the 40 development cases and compare them with the labels (needs Ollama)
	ollama pull qwen3.5:9b
	uv run python scripts/run_agent.py evaluation/development_cases.json data/cases/development
	uv run python scripts/score_development_cases.py data/cases/development
