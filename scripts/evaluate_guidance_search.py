"""Does the search find the right FINTRAC indicators? Compares it with plain keyword search.

Usage: uv run python scripts/evaluate_guidance_search.py

The questions and their right answers were written before looking at any search results.
"""

import json
from pathlib import Path

from moneytrail.guidance import keyword_search, search

QUESTIONS = Path(__file__).resolve().parents[1] / "evaluation" / "guidance_questions.json"


def main() -> None:
    questions = json.loads(QUESTIONS.read_text())
    for name, method in [("meaning", search), ("keywords", keyword_search)]:
        first, top_five, missed = 0, 0, []
        for item in questions:
            found = [indicator.indicator_id for indicator in method(item["question"], limit=5)]
            first += bool(found) and found[0] in item["relevant"]
            if set(found) & set(item["relevant"]):
                top_five += 1
            else:
                missed.append(item["question"])
        print(
            f"Search by {name}: right answer first in {first} of {len(questions)}, "
            f"in the top 5 in {top_five} of {len(questions)}"
        )
        for question in missed:
            print(f"  missed: {question}")


if __name__ == "__main__":
    main()
