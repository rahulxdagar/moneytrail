"""Let the agent investigate a list of alerts.

Usage: uv run python scripts/run_agent.py evaluation/development_cases.json data/cases/dev

Each case is saved as soon as it is done. If the run is stopped, start it again and it continues.
"""

import argparse
import asyncio
import json
from pathlib import Path

from moneytrail.agent.investigator import MODEL, investigate_alert


async def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("cases", type=Path)
    arguments.add_argument("output", type=Path)
    arguments.add_argument("--model", default=MODEL)
    options = arguments.parse_args()

    options.output.mkdir(parents=True, exist_ok=True)
    alerts = json.loads(options.cases.read_text())
    waiting = [a for a in alerts if not (options.output / f"{a}.json").exists()]
    print(f"{len(alerts) - len(waiting)} done, {len(waiting)} to go", flush=True)
    # One at a time: two cases at once each take twice as long, and need more memory.
    for alert_id in waiting:
        result = await investigate_alert(alert_id, options.model)
        (options.output / f"{alert_id}.json").write_text(json.dumps(result, indent=1))
        report = result["report"] or {"decision": "no report", "suspicion": None}
        print(
            f"{alert_id}: {report['decision']}, suspicion {report['suspicion']}, "
            f"{result['tool_calls']} tool calls, {result['repairs']} repairs, "
            f"{len(result['problems_left'])} problems left, {result['seconds']:.0f} s",
            flush=True,
        )


if __name__ == "__main__":
    asyncio.run(main())
