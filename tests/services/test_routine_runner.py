import asyncio
import unittest
from unittest.mock import AsyncMock, Mock

from edceleste.protocols.routine_protocol import RoutineProtocol
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.routine_runner import RoutineException, RoutineRunner


class TestRoutineRunner(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.routine = Mock(spec=RoutineProtocol)
        self.routine.get_reason_it_cannot_start.return_value = None
        self.routine.run = AsyncMock(return_value="Docking granted")
        self.runner = RoutineRunner(
            routines={RoutineName.REQUEST_DOCKING: self.routine}
        )

    async def run_docking(self) -> str:
        return await self.runner.run_routine(RoutineName.REQUEST_DOCKING)

    async def test_returns_the_result_of_the_routine(self):
        self.assertEqual(await self.run_docking(), "Docking granted")

    async def test_refuses_with_the_reason_without_running_the_routine(self):
        self.routine.get_reason_it_cannot_start.return_value = "The ship is docked."

        with self.assertRaisesRegex(RoutineException, "The ship is docked."):
            await self.run_docking()

        self.routine.run.assert_not_awaited()

    async def test_refuses_a_second_routine_while_one_is_running(self):
        first_may_finish = asyncio.Event()

        async def run_until_told():
            await first_may_finish.wait()
            return "Docking granted"

        self.routine.run = AsyncMock(side_effect=run_until_told)
        first_run = asyncio.create_task(self.run_docking())
        await asyncio.sleep(0)

        try:
            with self.assertRaisesRegex(RoutineException, "already running"):
                await asyncio.wait_for(self.run_docking(), timeout=1)
        finally:
            first_may_finish.set()
            await first_run

        self.routine.run.assert_awaited_once()

    async def test_is_free_again_after_the_routine_raises(self):
        self.routine.run.side_effect = [RuntimeError("Panel closed"), "Docking granted"]
        with self.assertRaises(RuntimeError):
            await self.run_docking()

        self.assertEqual(await self.run_docking(), "Docking granted")
