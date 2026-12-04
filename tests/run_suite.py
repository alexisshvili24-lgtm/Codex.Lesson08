"""Bounded diagnostic runner for TESTER; no changes to application state."""
import argparse
import asyncio
import faulthandler
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TESTS))


async def probe():
    print("PROBE: event loop entered", flush=True)
    await asyncio.sleep(0)
    print("PROBE: task scheduling completed", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true")
    mode.add_argument("--case", help="unittest name relative to tests directory")
    parser.add_argument("--timeout", type=int, default=120,
                        help="Hard deadline in seconds, includes imports and loop startup")
    args = parser.parse_args()
    if not 5 <= args.timeout <= 300:
        parser.error("--timeout must be 5..300 seconds")
    print(f"RUNNER Python {sys.version.split()[0]}, deadline {args.timeout}s", flush=True)
    faulthandler.enable()
    # Dump stacks and exit only this own process if even asyncio cannot start
    # or a blocking call prevents the inner coroutine deadlines from firing.
    faulthandler.dump_traceback_later(args.timeout, repeat=False, exit=True)
    try:
        if args.probe:
            print("PROBE: before asyncio.run", flush=True)
            asyncio.run(probe(), debug=False)
            print("PROBE: asyncio.run returned", flush=True)
            return 0
        print("RUNNER: loading tests", flush=True)
        loader = unittest.TestLoader()
        if args.case:
            suite = loader.loadTestsFromName(args.case)
        else:
            suite = loader.discover(str(TESTS), pattern="test_*.py")
        print(f"RUNNER: discovered {suite.countTestCases()} cases", flush=True)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() and not result.skipped else 1
    finally:
        faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    raise SystemExit(main())
