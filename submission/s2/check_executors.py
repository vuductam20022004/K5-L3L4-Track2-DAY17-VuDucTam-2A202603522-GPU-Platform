"""Contract checks, not benchmark timings: run with python -m submission.s2.check_executors."""
import asyncio
import operator
import unittest

from lab.s2.executors import run_async, run_processes


class ProcessContracts(unittest.TestCase):
    def test_spawn_pickling_multiargument_tasks_and_order(self):
        self.assertEqual(run_processes(pow, [(2, 8), (3, 3), (5, 2)], 2),
                         [256, 27, 25])

    def test_empty_tasks(self):
        self.assertEqual(run_processes(pow, [], 2), [])

    def test_worker_exception_is_not_swallowed(self):
        with self.assertRaises(ZeroDivisionError):
            run_processes(operator.floordiv, [(1, 0)], 2)


class AsyncContracts(unittest.IsolatedAsyncioTestCase):
    async def test_concurrency_limit_and_input_order(self):
        active = peak = 0
        finished = []

        async def task(index, multiplier):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.04 if index == 0 else 0.002)
                finished.append(index)
                return index * multiplier
            finally:
                active -= 1

        result = await run_async(task, [(i, 10) for i in range(6)], 2)
        self.assertEqual(result, [0, 10, 20, 30, 40, 50])
        self.assertEqual(peak, 2)
        self.assertEqual(active, 0)
        self.assertNotEqual(finished, list(range(6)))

    async def test_empty_tasks(self):
        async def unexpected():
            self.fail("empty input must not call the coroutine")
        self.assertEqual(await run_async(unexpected, [], 2), [])

    async def test_nonpositive_limit_is_rejected(self):
        for n in (0, -1):
            with self.assertRaises(ValueError):
                await run_async(asyncio.sleep, [(0,)], n)


if __name__ == "__main__":
    unittest.main()
