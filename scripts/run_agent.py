"""Let the agent investigate a list of alerts.

Usage: uv run python scripts/run_agent.py evaluation/development_cases.json data/cases/dev

Each case is saved as soon as it is done. If the run is stopped, start it again and it continues.
It rests between cases, and stops a case if the computer gets hot.
"""

import argparse
import asyncio
import json
from functools import partial
from pathlib import Path

from moneytrail.agent.investigator import MODEL, investigate_alert
from moneytrail.heat import TooHot, run_cool


def failed_case(alert_id: str, model: str, error: Exception) -> dict:
    """A failure is a result too: it is saved and counted, not hidden."""
    while isinstance(error, ExceptionGroup):
        error = error.exceptions[0]
    return {
        "alert_id": alert_id,
        "model": model,
        "report": None,
        "problems_left": [f"{type(error).__name__}: {error}"],
        "repairs": 0,
        "tool_calls": 0,
        "seconds": 0.0,
        "messages": [],
    }


async def main() -> None:
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("cases", type=Path)
    arguments.add_argument("output", type=Path)
    arguments.add_argument("--model", default=MODEL)
    arguments.add_argument("--rest", type=int, default=60, help="seconds to rest between cases")
    arguments.add_argument(
        "--full-speed",
        action="store_true",
        help="no rests, and work on even if the computer is hot",
    )
    options = arguments.parse_args()

    options.output.mkdir(parents=True, exist_ok=True)
    alerts = json.loads(options.cases.read_text())
    waiting = [a for a in alerts if not (options.output / f"{a}.json").exists()]
    print(f"{len(alerts) - len(waiting)} done, {len(waiting)} to go", flush=True)
    # One at a time: two cases at once each take twice as long, and need more memory.
    for number, alert_id in enumerate(waiting):
        if number and not options.full_speed:
            await asyncio.sleep(options.rest)
        try:
            result = await run_cool(
                partial(investigate_alert, alert_id, options.model), full_speed=options.full_speed
            )
        except TooHot as error:
            raise SystemExit(str(error)) from None
        except Exception as error:  # noqa: BLE001 - one failed case must not stop the whole run
            result = failed_case(alert_id, options.model, error)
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
