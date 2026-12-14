import asyncio
import threading
import unittest
from unittest.mock import AsyncMock, Mock

from edceleste.protocols.routine_protocol import RoutineProtocol
from edceleste.services.models.routine_name import RoutineName
from edceleste.services.routine_runner import (
    RoutineException,
    RoutineRunner,
    RoutineStoppedByPilotException,
)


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

    async def test_hands_the_arguments_to_the_routine(self):
        await self.runner.run_routine(
            RoutineName.REQUEST_DOCKING, {"system_name": "Colonia"}
        )

        self.routine.run.assert_awaited_once_with({"system_name": "Colonia"})

    async def start_a_routine_that_runs_until_stopped(self) -> asyncio.Task:
        """The fake routine works like a real one: it waits in its own task and
        stop() cancels that task."""
        self.threads_that_called_stop = []

        async def run_until_stopped(arguments):
            self.routine_task = asyncio.create_task(asyncio.sleep(10))
            await self.routine_task

        def stop():
            self.threads_that_called_stop.append(threading.get_ident())
            self.routine_task.cancel()

        self.routine.run = AsyncMock(side_effect=run_until_stopped)
        self.routine.stop.side_effect = stop
        run = asyncio.create_task(self.run_docking())
        await asyncio.sleep(0.01)
        return run

    async def test_stopped_routine_raises_routine_stopped_by_pilot(self):
        run = await self.start_a_routine_that_runs_until_stopped()

        self.runner.stop_current_routine()

        with self.assertRaisesRegex(RoutineStoppedByPilotException, "RequestDocking"):
            await asyncio.wait_for(run, timeout=1)

    async def test_stops_the_routine_on_the_event_loop_when_called_from_another_thread(
        self,
    ):
        await self.start_a_routine_that_runs_until_stopped()
        # Only records: a task cancelled from another thread would never wake up
        # and hang the test instead of failing it
        self.routine.stop.side_effect = lambda: self.threads_that_called_stop.append(
            threading.get_ident()
        )

        keyboard_thread = threading.Thread(target=self.runner.stop_current_routine)
        keyboard_thread.start()
        keyboard_thread.join()
        await asyncio.sleep(0.01)

        self.assertEqual(self.threads_that_called_stop, [threading.get_ident()])

    async def test_stop_does_nothing_when_no_routine_runs(self):
        await self.run_docking()

        self.runner.stop_current_routine()
        await asyncio.sleep(0)

        self.routine.stop.assert_not_called()

    async def test_cancelling_the_caller_stays_a_cancellation(self):
        run = await self.start_a_routine_that_runs_until_stopped()

        run.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(run, timeout=1)

    async def test_is_free_again_after_the_pilot_stops_the_routine(self):
        run = await self.start_a_routine_that_runs_until_stopped()
        self.runner.stop_current_routine()
        with self.assertRaises(RoutineStoppedByPilotException):
            await asyncio.wait_for(run, timeout=1)

        self.routine.run = AsyncMock(return_value="Docking granted")

        self.assertEqual(await self.run_docking(), "Docking granted")

    async def test_refuses_with_the_reason_without_running_the_routine(self):
        self.routine.get_reason_it_cannot_start.return_value = "The ship is docked."

        with self.assertRaisesRegex(RoutineException, "The ship is docked."):
            await self.run_docking()

        self.routine.run.assert_not_awaited()

    async def test_refuses_a_second_routine_while_one_is_running(self):
        first_may_finish = asyncio.Event()

        async def run_until_told(arguments):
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
