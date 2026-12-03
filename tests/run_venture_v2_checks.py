"""Focused runner. The selector tick accommodates restricted Linux sandbox event loops."""
import asyncio
import selectors
import sys
import unittest


class SandboxPolicy(asyncio.DefaultEventLoopPolicy):
    def new_event_loop(self):
        loop = asyncio.SelectorEventLoop(selectors.SelectSelector())

        def tick():
            if not loop.is_closed():
                loop.call_later(0.02, tick)
        loop.call_soon(tick)
        return loop


if __name__ == '__main__':
    asyncio.set_event_loop_policy(SandboxPolicy())
    names = sys.argv[1:] or [
        'tests.test_venture_v2_calculations', 'tests.test_venture_v2_imports', 'tests.test_venture_v2_jobs',
        'tests.test_venture_v2_tracking', 'tests.test_venture_v2_providers', 'tests.test_venture_v2_projects_api',
        'tests.test_venture_v2_repository', 'tests.test_venture_v2_workflow',
        'tests.test_venture_v2_prompt_contracts',
        'tests.test_venture_v2_lifespan',
    ]
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
    sys.exit(not result.wasSuccessful())
