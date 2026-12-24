# Run `make all` to go from nothing to tested tables.
DBT = uv run dbt
DBT_FLAGS = --project-dir transform --profiles-dir transform

.PHONY: all download load build test explore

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
