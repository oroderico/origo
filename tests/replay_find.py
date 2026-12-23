#!/usr/bin/env python3
"""Type address endings into Find by ending in the real app, through origo-replay.

    python3 tests/replay_find.py path/to/origo-replay

Run by ctest. The wallet is the BIP39 test mnemonic, eleven "abandon" and
"about", whose first BIP84 address is published in BIP84 and ends in "306fyu".
As in replay_quiz.py, screens are compared by their frame hashes with the same
screen reached another way.
"""

import sys

from replay_quiz import WALLET_12, last_frame

ENDING, WRONG = "306fyu", "306fyq"
DIGITS_LAST = "fyu306"

# From the wallet to Find by ending: Addresses, then its third row.
FIND = WALLET_12 + "nnns" + "nn"
BACKSPACE, PAGE, ACCEPT = "\b", "\t", "\r"
# The characters bech32 leaves on the letter and digit pages, in cursor order,
# and the one the cursor starts on.
PAGES = ("acdefghjklmnpqrstuvwxyz", "234567890")
STARTS = ("p", "0")
# From OK to the entry screen again, by the arrow of the answer. A search waits
# for a key once per ten indices: the hit is in the first ten, a miss goes
# through all thousand.
HIT, MISS = "st" + "ps", "s" + "t" * 100 + "ps"


class Entry:
    """The entry screen's cursor, turning characters into button presses."""

    def __init__(self, keys=FIND + "s"):
        self.keys, self.used, self.page, self.at = keys, 0, 0, STARTS[0]

    def press(self, key):
        """Move to `key` the shorter way round and press it."""
        ring = (PAGES[self.page] if self.used < 6 else "") + BACKSPACE + PAGE + (ACCEPT if self.used == 6 else "")
        steps = (ring.index(key) - ring.index(self.at)) % len(ring)
        self.keys += ("n" * steps if steps <= len(ring) // 2 else "p" * (len(ring) - steps)) + "s"
        self.at = key
        if key == PAGE:
            self.page = 1 - self.page
            self.at = STARTS[self.page]
        elif key == BACKSPACE:
            self.used -= 1
        elif key != ACCEPT:
            self.used += 1
            if self.used == 6:
                self.at = ACCEPT
        return self

    def type(self, text):
        for character in text:
            if character not in PAGES[self.page]:
                self.press(PAGE)
            self.press(character)
        return self

    def then(self, keys):
        """Presses on other screens, after which the entry screen is back."""
        self.keys += keys
        return self

    def leave(self):
        """Delete everything, then once more to leave."""
        while self.used >= 0:
            self.press(BACKSPACE)
        return self


def main():
    replay = sys.argv[1]

    def shows(entry, keys=""):
        return last_frame(replay, (entry if isinstance(entry, str) else entry.keys) + keys)

    typed = Entry().type(ENDING)
    full = shows(typed)
    found = shows(typed, "st")
    # Leaving without having typed anything, which never depended on the cursor.
    left = shows(Entry().leave())
    checks = {
        "OK is under the cursor once the ending is complete": found not in (full, shows(typed, "s")),
        "the next button leaves OK": shows(typed, "n") != full,
        "the previous button leaves OK": shows(typed, "p") != full,
        "the cursor goes round to OK again": shows(typed, "nnn") == full,
        "a wrong ending is corrected and found":
            shows(Entry().type(WRONG).press(BACKSPACE).type(ENDING[-1]), "st") == found,
        "a full ending is deleted and the screen left": shows(Entry().type(ENDING).leave()) == left,
        "an ending completed on the digit page too": shows(Entry().type(DIGITS_LAST).leave()) == left,
        "after a hit the ending is still there": shows(typed, HIT) == full,
        "after a hit the screen can be left": shows(Entry().type(ENDING).then(HIT).leave()) == left,
        "after a miss the ending is corrected and found":
            shows(Entry().type(WRONG).then(MISS).press(BACKSPACE).type(ENDING[-1]), "st") == found,
    }
    for name, passed in checks.items():
        print("ok  " if passed else "FAIL", name)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
