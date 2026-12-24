"""Keeps long runs from overheating the computer.

Running a language model for a long time makes a laptop hot. macOS reports how hot it is as a level:
0 is normal, 1 is warm, 2 is hot, at 3 it is about to go to sleep to protect itself, and at 4 it does.
On other systems the level is always 0.
"""

import asyncio
import subprocess
import sys
from collections.abc import Awaitable, Callable

WARM, HOT, ABOUT_TO_SLEEP = 1, 2, 3
MAX_TIMES_HOT = 2


class TooHot(Exception):
    """The computer got hot again and again, so the run has to stop."""


def heat_level() -> int:
    if sys.platform != "darwin":
        return 0
    output = subprocess.run(
        ["/usr/bin/notifyutil", "-g", "com.apple.system.thermalpressurelevel"],
        capture_output=True,
        text=True,
        timeout=5,
        check=True,
    ).stdout
    return int(output.split()[-1])


async def run_cool[Result](
    work: Callable[[], Awaitable[Result]],
    level: Callable[[], int] = heat_level,
    check_every: float = 2,
    cool_down: float = 120,
    full_speed: bool = False,
) -> Result:
    """Do the work only while the computer is cool enough.

    Waits until it is no longer warm before starting. If it gets hot, the work is stopped at once
    and started again after a break. After the second time the run stops.
    At full speed, heat is ignored until the computer is about to go to sleep.
    """
    warm, hot = (ABOUT_TO_SLEEP, ABOUT_TO_SLEEP) if full_speed else (WARM, HOT)
    for _ in range(MAX_TIMES_HOT):
        while level() >= warm:
            await asyncio.sleep(check_every)
        task = asyncio.ensure_future(work())
        try:
            while not task.done():
                if level() >= hot:
                    break
                await asyncio.wait([task], timeout=check_every)
            if task.done():
                return task.result()
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        print("The computer is hot. Taking a break.", flush=True)
        await asyncio.sleep(cool_down)
    raise TooHot("The computer got hot twice. Let it cool down, then start the run again.")
