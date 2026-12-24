"""Download FINTRAC's money laundering indicators and make them searchable.

Usage: uv run python scripts/load_guidance.py
Needs the database from docker-compose.yml and Ollama with the bge-m3 model.
"""

import urllib.request

from moneytrail.guidance import SOURCE_URL, parse_indicators, store


def main() -> None:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        page = response.read().decode("utf-8")
    indicators = parse_indicators(page)
    if len(indicators) < 50:
        raise SystemExit(f"Found only {len(indicators)} indicators. Has the page changed?")
    store(indicators)
    print(f"Stored {len(indicators)} indicators")


if __name__ == "__main__":
    main()
