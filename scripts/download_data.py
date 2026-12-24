"""Download the HI-Small files of the IBM anti money laundering dataset from Kaggle.

Usage: uv run python scripts/download_data.py

The full dataset is about 41.6 GB, so this fetches only the three HI-Small files (about 510 MB).
No Kaggle account is needed. Files that are already complete are skipped.
"""

from pathlib import Path

import kagglehub

# Pinned to version 8, so that everyone who runs this gets the same data.
DATASET = "ealtman2019/ibm-transactions-for-anti-money-laundering-aml/versions/8"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

# File name and its exact size in bytes on Kaggle, to catch broken downloads.
FILES = {
    "HI-Small_Trans.csv": 475_664_283,
    "HI-Small_accounts.csv": 34_053_187,
    "HI-Small_Patterns.txt": 323_844,
}


def is_complete(path: Path, size: int) -> bool:
    return path.exists() and path.stat().st_size == size


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name, size in FILES.items():
        path = RAW_DIR / name
        if is_complete(path, size):
            print(f"{name}: already downloaded")
            continue
        kagglehub.dataset_download(DATASET, path=name, output_dir=str(RAW_DIR), force_download=True)
        if not is_complete(path, size):
            raise SystemExit(f"{name}: expected {size:,} bytes. Delete it and run this again.")
        print(f"{name}: downloaded")


if __name__ == "__main__":
    main()
