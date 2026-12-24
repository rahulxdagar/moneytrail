import asyncio

import pytest

from moneytrail.heat import TooHot, run_cool


def run(work, levels, **options):
    """`levels` are the heat levels seen one after another. The last one stays."""
    remaining = list(levels)

    def level():
        return remaining.pop(0) if len(remaining) > 1 else remaining[0]

    return asyncio.run(run_cool(work, level, check_every=0.001, cool_down=0.001, **options))


def test_work_runs_when_it_is_cool():
    async def work():
        return "done"

    assert run(work, [0]) == "done"


def test_work_waits_until_it_is_no_longer_warm():
    async def work():
        return "done"

    assert run(work, [1, 1, 0]) == "done"


def test_work_is_stopped_when_it_gets_hot_and_then_tried_again():
    events = []

    async def work():
        events.append("start")
        if len(events) > 1:
            return "done"
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            events.append("stopped")
            raise

    assert run(work, [0, 0, 2, 1, 0]) == "done"
    assert events == ["start", "stopped", "start"]


def test_run_gives_up_when_it_keeps_getting_hot():
    async def work():
        await asyncio.sleep(60)

    with pytest.raises(TooHot):
        run(work, [0, 2, 0, 3, 0])


def test_errors_of_the_work_are_passed_on():
    async def work():
        raise ValueError("broken")

    with pytest.raises(ValueError, match="broken"):
        run(work, [0])


def test_full_speed_ignores_heat_until_the_computer_is_about_to_sleep():
    async def work():
        await asyncio.sleep(0.01)
        return "done"

    assert run(work, [2], full_speed=True) == "done"
    with pytest.raises(TooHot):
        run(work, [2, 3, 2, 3, 2], full_speed=True)
