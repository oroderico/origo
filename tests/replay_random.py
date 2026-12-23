#!/usr/bin/env python3
"""Press random keys in the real app and look for crashes.

    python3 tests/replay_random.py path/to/origo-screens [scripts [first]]

Run by ctest, where the sanitizer build is the one that matters. Each script
follows a flow of tests/flows up to a random point, so that the screens deep in
the app are reached, and then presses keys at random. A script is a number, and
the same number always presses the same keys while tests/flows is unchanged.

The app may end only by running out of keys or by restarting where it is meant
to: at the session timeout or at Erase and restart. Any other restart is
seedtool_require catching something that should be impossible.
"""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import sys

from replay_flows import EXPECTED, unsqueeze

SCRIPTS = 120
RANDOM_KEYS = 250


def flow_keys(path):
    """Every key of an expected file, from boot."""
    lines = path.read_text().splitlines()
    keys = lines.pop(0).split()[1] if lines[0].startswith("start ") else ""
    return unsqueeze(keys + "".join(line.split(" ", 1)[0] for line in lines))


def script(number, flows):
    chosen = random.Random(number)
    keys = chosen.choice(flows)
    # Two timeouts in a row end the session, so they are rare.
    return keys[: chosen.randint(1, len(keys))] + "".join(chosen.choices("npst", (40, 20, 38, 2), k=RANDOM_KEYS))


def problem(binary, keys):
    """What went wrong with a script, or None."""
    try:
        run = subprocess.run([binary, keys], capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return "did not finish"
    if run.returncode:
        return f"exit status {run.returncode}\n{run.stderr}"
    lines = run.stdout.splitlines()
    if lines[-1] == "end":
        return None
    screen = json.loads(next(line for line in reversed(lines) if line.startswith("screen ")).split(" ", 1)[1])
    if lines[-1] == "restart":
        if screen["title"] == "Session timeout":
            return None
        if screen["kind"] == "list" and screen["items"][screen["selected"]] == "Erase and restart":
            return None
    return f"{lines[-1]} on {screen}"


def main():
    binary = sys.argv[1]
    count = int(sys.argv[2]) if len(sys.argv) > 2 else SCRIPTS
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    flows = [flow_keys(path) for path in sorted(EXPECTED.glob("*.txt"))]
    assert flows, f"no flows in {EXPECTED}"
    numbers = range(first, first + count)
    scripts = [script(number, flows) for number in numbers]
    failures = 0
    with ThreadPoolExecutor() as pool:
        for number, keys, found in zip(numbers, scripts, pool.map(lambda keys: problem(binary, keys), scripts)):
            if found:
                failures += 1
                print(f"FAIL script {number}: {found}\n  {Path(binary).name} {keys}")
    print(f"{count - failures} of {count} scripts passed")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
