# Run `make all` to go from nothing to a loaded database.
.PHONY: all download load test

all: download load

download:  ## Fetch the three HI-Small files from Kaggle
	uv run python scripts/download_data.py

load:  ## Copy the files into DuckDB, unchanged
	uv run python scripts/load_raw.py

test:  ## Check the Python code
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q
