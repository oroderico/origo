#!/usr/bin/env python3
"""Walk the backup quiz of a new seed in the real app, through origo-replay.

    python3 tests/replay_quiz.py path/to/origo-replay

Run by ctest. The seed is all tails: "abandon" eleven or twenty-three times,
then "about" or "art". Screens are compared by origo-replay's frame hashes with
the same screen reached another way, so nothing here pins what a frame looks
like, only which one it is.
"""

import subprocess
import sys

# p = left button, n = right button, s = both, t = timeout.
# Quiz answers: "a" is fourteen keys left of the keyboard's centre, the cursor
# then rests on "b", and the ten words in "ab" are listed.
AB = "p" * 14 + "s" + "s"
ABANDON = AB + "s"
ABILITY = AB + "ns"
ABOUT = AB + "nnns"

# The wallet of the same 12 words made by Complete checksum, which has no quiz
# (tools/make_screens.py explains the keys).
WALLET_12 = "t" + "snss" + "ns" + "sssss" * 11 + "n" * 7 + "nns"


def to_quiz(words):
    """Keys from boot to the quiz's first word, for an all-tails seed."""
    made, loose = (11, 7) if words == 12 else (23, 3)
    pages = (made + 1) // 4
    return (
        "tss" + "nns"  # New Seed, From entropy, Coin flips
        + ("s" if words == 12 else "ns") + "s"  # length, Start
        + ("n" * 11 + "s") * made
        + "n" * pages + "s"  # the review's pages, then its tick
        + "n" * loose
        + "n" * pages + "s"  # the word list's pages, then its tick
        + "s"  # Start quiz
    )


def last_frame(replay, keys):
    out = subprocess.run([replay, keys], check=True, capture_output=True, text=True).stdout.split("\n")
    assert "end" in out, "the app restarted before the script ended"
    return [line for line in out if line.startswith("frame ")][-1]


def main():
    replay = sys.argv[1]

    def shows(keys):
        return last_frame(replay, keys)

    wallet = shows(WALLET_12)
    quiz = to_quiz(12)
    mismatch = shows(quiz + ABILITY)
    first = shows(quiz)
    checks = {
        "a wrong first word is refused": mismatch not in (first, shows(quiz + ABANDON), wallet),
        "12 words: the fifth question is the last word, not the wallet": shows(quiz + ABANDON * 4 + "s") != wallet,
        "12 words: a wrong last word is refused": shows(quiz + ABANDON * 5) == mismatch,
        "12 words: a refused last word starts the quiz over": shows(quiz + ABANDON * 5 + "s") == first,
        "12 words: the right last word opens the wallet": shows(quiz + ABANDON * 4 + ABOUT + "s") == wallet,
        "24 words: a wrong last word is refused": shows(to_quiz(24) + ABANDON * 9) == mismatch,
        "24 words: the first eight answers are accepted": shows(to_quiz(24) + ABANDON * 8) != mismatch,
    }
    for name, passed in checks.items():
        print("ok  " if passed else "FAIL", name)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
