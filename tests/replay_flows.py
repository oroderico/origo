#!/usr/bin/env python3
"""Walk whole flows of the real app and check every screen on the way.

    python3 tests/replay_flows.py path/to/origo-screens [--update] [flow ...]

Run by ctest. Each flow is checked twice. What it shows is compared with
tests/flows/<flow>.txt, which a person has read; and the words, keys, addresses
and QR payloads in it are compared with tools/origo_verify.py, which shares no
code with the firmware.

--update writes what the app shows now over the expected files. Read the diff
before committing it: it is what the change does to the screens.

A line of an expected file is the keys pressed and the screen they were pressed
on. p is the left button, n the right, s both, t a timeout; 14n is n fourteen
times. The cursor is in [brackets], < is the back arrow, "ok" the tick and
"next" the forward arrow. Moving a cursor over a list, a keyboard or a digit is
not a line of its own. All seeds here are published test vectors.
"""

import argparse
import base64
from concurrent.futures import ProcessPoolExecutor
import difflib
from functools import cache, partial
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).parents[1]
EXPECTED = ROOT / "tests/flows"
SPEC = importlib.util.spec_from_file_location("origo_verify", ROOT / "tools/origo_verify.py")
verify = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verify)
# Its curve arithmetic is plain Python, and the flows ask for the same few keys
# over and over.
for slow in ("master", "pubkey", "child_private", "addresses"):
    setattr(verify, slow, cache(getattr(verify, slow)))

# BIP39's own vectors (github.com/trezor/python-mnemonic, vectors.json).
ZERO = "abandon " * 11 + "about"
LEGAL = "legal winner thank year wave sausage worth useful legal winner thank yellow"
OZONE = "ozone drill grab fiber curtain grace pudding thank cruise elder eight picnic"
HAMSTER = (
    "hamster diagram private dutch cause delay private meat slide toddler razor book "
    "happy fancy gospel tennis maple dilemma loan word shrug inflict delay length"
)
VOID = (
    "void come effort suffer camp survey warrior heavy shoot primary clutch crush "
    "open amazing screen patrol group space point ten exist slush involve unfold"
)

BACKSPACE, PAGE, ACCEPT = "\b", "\t", "\r"
KEY_NAMES = {BACKSPACE: "backspace", PAGE: "page", ACCEPT: "OK", " ": "space"}
# Screens where up and down only move a cursor.
CURSOR_KINDS = ("list", "keyboard", "digits", "value")


def squeeze(keys):
    """"nnnns" as "4ns"."""
    return re.sub(r"([pnst])\1{2,}", lambda run: f"{len(run[0])}{run[1]}", keys)


def unsqueeze(keys):
    return re.sub(r"(\d+)([pnst])", lambda run: int(run[1]) * run[2], keys)


def named(key):
    return KEY_NAMES.get(key, key)


def describe(screen):
    """One line for a screen."""
    kind, selected = screen["kind"], screen.get("selected")

    def control(name, shown):
        return f"[{shown}]" if selected == name else shown

    parts = [screen["title"] or kind]
    if screen.get("fingerprint"):
        parts[0] += screen["fingerprint"]
    if screen.get("back"):
        parts.append(control("back", "<"))
    if kind == "list":
        top = screen["top"]
        parts += [control(top + i, item) for i, item in enumerate(screen["items"][top : top + 3])]
    elif kind == "keyboard":
        parts += [screen["text"], f"[{named(screen['keys'][selected])}]"]
    elif kind == "digits":
        text, active = screen["text"], screen["active"]
        parts.append(f"{text[:active]}[{named(text[active])}]")
    elif kind == "value":
        parts.append(f"[{named(screen['text'])}]")
    elif kind == "qr":
        parts += [control("back", "<"), control("shade", "sun"), f"QR {screen['view']}"]
        parts.append(screen["text"] if "text" in screen else "bytes " + screen["hex"])
    else:
        parts += [line for line in screen.get("lines", ()) if line]
    if "tally" in screen:
        parts.append("{}/{}".format(*screen["tally"]))
    if screen.get("counter"):
        parts.append(screen["counter"])
    if screen.get("confirm"):
        shown = {"tick": "ok", "forward": "next", "dim": "(ok)"}[screen["confirm"]]
        parts.append(control("confirm", shown))
    return " | ".join(parts)


class App:
    """The app, a key at a time. Every step says which screen it expects, so a
    flow that goes astray stops there rather than pressing on."""

    def __init__(self, binary):
        self.process = subprocess.Popen(
            [binary, "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        self.screen = None
        self.ended = None
        self.lines = []
        self.start = ""
        self.moves = ""
        self._read()

    def close(self):
        self.process.stdin.close()
        self.process.stdin = None
        _, errors = self.process.communicate(timeout=60)
        assert self.process.returncode == 0, errors

    def _read(self):
        for line in self.process.stdout:
            word, _, rest = line.rstrip("\n").partition(" ")
            if word == "screen":
                self.screen, self.named_screen = json.loads(rest), True
            elif word == "frame":
                assert self.named_screen, "a screen host/screen_text.c does not describe"
                self.named_screen = False
            elif word == "wait":
                return
            elif word == "restart":
                self.ended = word
                return
        raise AssertionError(f"the app stopped: {self.process.stderr.read()}")

    def press(self, key):
        assert not self.ended, "the app has restarted"
        self.moves += key
        if key in "st" or self.screen["kind"] not in CURSOR_KINDS:
            self._log()
        self._send(key)

    def _send(self, key):
        self.process.stdin.write(key)
        self.process.stdin.flush()
        self._read()

    def idle(self, timeouts=1):
        """Nobody presses anything until the session warning. A screen that
        redraws every second is one line here, not one for each second."""
        assert not self.ended, "the app has restarted"
        self.moves += "t" * timeouts
        self._log()
        for _ in range(timeouts):
            assert self.screen["title"] != "Session timeout", "the session warning came early"
            self._send("t")
            assert not self.ended, "the app restarted without a warning"
        self.on("Session timeout")

    def _log(self):
        self.lines.append(f"{squeeze(self.moves):<5} {describe(self.screen)}")
        self.moves = ""

    def begin(self):
        """What came before is how the flow is reached, not part of it."""
        self.start = squeeze("".join(unsqueeze(line.split(" ", 1)[0]) for line in self.lines))
        self.lines = []

    def transcript(self):
        self.lines.append(f"{'':<5} {self.ended or describe(self.screen)}")
        return (f"start {self.start}\n" if self.start else "") + "\n".join(self.lines) + "\n"

    def on(self, title, kind=None):
        shown = self.screen["title"] or ""
        assert shown.startswith(title) and kind in (None, self.screen["kind"]), (
            f"expected {title!r}, the app shows: {describe(self.screen)}"
        )

    def _until(self, key, reached, wanted):
        for _ in range(80):
            if reached():
                return
            self.press(key)
        raise AssertionError(f"no {wanted} on: {describe(self.screen)}")

    def select(self, name):
        """Move to the arrow ("back"), "confirm" or "shade", and take it."""
        self._until("n", lambda: self.screen["selected"] == name, name)
        self.press("s")

    def choose(self, title, *items):
        """Take a row of a list; then, for each further item, of the list it
        opens."""
        self.on(title, "list")
        for item in items:
            assert self.screen["kind"] == "list", describe(self.screen)

            def reached():
                at = self.screen["selected"]
                return isinstance(at, int) and self.screen["items"][at] == item

            self._until("n", reached, item)
            self.press("s")

    def accept(self, title):
        self.on(title)
        self.select("confirm")

    def back(self, title):
        self.on(title)
        self.select("back")

    def read(self, title):
        """Every page's lines, read to the end; the cursor is left past the
        last page, on the confirm or the arrow."""
        self.on(title, "text")
        lines = []
        while self.screen["selected"] == "body":
            lines += [line for line in self.screen["lines"] if line]
            self.press("n")
        return lines

    def key(self, key):
        """One key of a keyboard."""
        assert self.screen["kind"] == "keyboard", describe(self.screen)
        self._until("n", lambda: self.screen["keys"][self.screen["selected"]] == key, named(key))
        self.press("s")

    def value(self, value):
        """A face on a carousel, or a digit in its box."""

        def current():
            if self.screen["kind"] == "value":
                return self.screen["text"]
            assert self.screen["kind"] == "digits", describe(self.screen)
            return self.screen["text"][self.screen["active"]]

        self._until("p", lambda: current() == str(value), named(str(value)))
        self.press("s")

    def flips(self, title, bits):
        for bit in bits:
            self.on(title, "tally")
            self.press("p" if bit == "1" else "n")

    def number(self, title, number):
        self.on(title, "keyboard")
        for digit in str(number):
            self.key(digit)
        self.key(ACCEPT)

    def word(self, word):
        """A word by its letters, from the list once it is short enough."""
        for letter in word:
            if self.screen["kind"] == "list":
                break
            self.key(letter)
        self.choose("Word ", word)

    def word_number(self, number):
        for digit in str(number):
            self.value(digit)
        if len(str(number)) < 4:
            self.value(ACCEPT)
        self.accept("Word ")

    def passphrase(self, text):
        self.on("Passphrase ", "keyboard")
        for character in text:
            for _ in range(4):
                if character in self.screen["keys"]:
                    break
                self.key(PAGE)
            self.key(character)
        self.key(ACCEPT)

    def address_ending(self, ending):
        self.on("Last 6 ", "keyboard")
        for character in ending:
            for _ in range(3):
                if character in self.screen["keys"]:
                    break
                self.key(PAGE)
            self.key(character)
        self.key(ACCEPT)

    def bbqr(self, title):
        """The value an animated QR carries, decoded from its frames."""
        parts, total = {}, None
        while total is None or len(parts) < total:
            self.on(title, "qr")
            frame = self.screen["text"]
            assert frame[:4] == "B$2U", frame
            total, index = int(frame[4:6], 36), int(frame[6:8], 36)
            assert index not in parts, "a part came round before all were shown"
            parts[index] = frame[8:]
            self.press("t")
        joined = "".join(parts[i] for i in range(total))
        return base64.b32decode(joined + "=" * (-len(joined) % 8)).decode()


def same(what, shown, expected):
    assert shown == expected, f"{what}: the app shows {shown!r}, origo_verify.py says {expected!r}"


def unnumbered(lines):
    """["01. legal", ...] as "legal ...", having checked the numbers."""
    for position, line in enumerate(lines, 1):
        assert line.startswith(f"{position:02}. "), line
    return " ".join(line.split()[-1] for line in lines)


def wallet_is(app, mnemonic, passphrase=""):
    app.on("Wallet @", "list")
    fingerprint = verify.addresses(mnemonic, passphrase, 0)[0]
    same("fingerprint", app.screen["fingerprint"], fingerprint)
    return fingerprint


def open_wallet(app, mnemonic):
    """A wallet, by the shortest road: this is not the flow under test."""
    count = len(mnemonic.split())
    app.press("t")
    app.choose("Origo", "Restore Seed", f"{count} words", "Type the letters")
    for word in mnemonic.split():
        app.word(word)
    app.accept("Review words")
    app.accept("Checksum valid")
    wallet_is(app, mnemonic)
    app.begin()


def bits_of(mnemonic):
    """The mnemonic as what is rolled, flipped or drawn for it: the eleven bits
    of every word but the last, and the last word's loose bits."""
    entropy = verify.mnemonic_entropy(mnemonic)
    bits = "".join(f"{byte:08b}" for byte in entropy)
    loose = 7 if len(entropy) == 16 else 3
    return [bits[i : i + 11] for i in range(0, len(bits) - loose, 11)], bits[-loose:]


def new_seed(app, mnemonic, source, review, enter_word):
    """New Seed from the intro to the wallet. `enter_word(position, bits)` makes
    one word up to its confirmation."""
    words = mnemonic.split()
    app.press("t")
    app.choose("Origo", "New Seed", "From entropy", source, f"{len(words)} words")
    app.accept(source)
    made, loose = bits_of(mnemonic)
    for position, bits in enumerate(made, 1):
        enter_word(position, bits)
        app.on(f"Word {position}/{len(made)}", "text")
        same("word", app.screen["lines"][1].split(), [f"{int(bits, 2) + 1:04}", words[position - 1]])
        app.accept("Word ")
    same("reviewed words", unnumbered(app.read(review)), " ".join(words[:-1]))
    app.accept(review)
    app.flips("Final bits", loose)
    same("mnemonic", unnumbered(app.read("BIP39 words")), mnemonic)
    app.accept("BIP39 words")
    app.accept("Confirm backup")
    for position in [*range(2, len(words), 3), len(words)]:
        app.on(f"Word {position}/{len(words)}")
        app.word(words[position - 1])
    app.back("Backup confirmed")
    wallet_is(app, mnemonic)


def new_seed_d6(app):
    """12 words from D6 dice, going back over a roll."""

    def enter(position, bits):
        faces = [int(bits[i : i + 2], 2) + 1 for i in range(0, 10, 2)]
        # The last roll keeps one bit: 1 and 2 are 0, 3 and 4 are 1. Both faces
        # of each are used.
        faces.append(1 + 2 * int(bits[10]) + position % 2)
        for roll, face in enumerate(faces, 1):
            app.on(f"Word {position}/11, roll {roll}/6", "value")
            if (position, roll) == (2, 3):
                app.value(BACKSPACE)
                app.on("Word 2/11, roll 2/6", "value")
                app.value(faces[1])
            app.value(face)

    new_seed(app, LEGAL, "D6 dice", "Check the rolls", enter)


def new_seed_d20(app):
    """24 words from D20 dice, rolling a finished word again."""

    def enter(position, bits):
        # The last roll keeps three bits, so it has two faces for each.
        faces = [int(bits[:4], 2) + 1, int(bits[4:8], 2) + 1, 2 * int(bits[8:], 2) + 1 + position % 2]
        if position == 3:
            for _ in range(3):
                app.value(16)
            app.back("Word 3/23")
            app.accept("Roll word 3 again?")
        for roll, face in enumerate(faces, 1):
            app.on(f"Word {position}/23, roll {roll}/3", "value")
            app.value(face)

    new_seed(app, HAMSTER, "D20 dice", "Check the rolls", enter)


def new_seed_coins(app):
    """12 words from coin flips, undoing one."""

    def enter(position, bits):
        if position == 1:
            app.flips("Word 1/11, flip", bits[:4] + ("0" if bits[4] == "1" else "1"))
            app.press("s")
            app.on("Word 1/11, flip 5/11")
            bits = bits[4:]
        app.flips(f"Word {position}/11, flip", bits)

    new_seed(app, OZONE, "Coin flips", "Check the flips", enter)


def new_seed_tickets(app):
    """24 words from SeedPicker tickets, with a draw past 2048."""

    def draw(position, ticket, die):
        app.number(f"Ticket, word {position}/23", ticket)
        app.on(f"T{ticket} die, word {position}/23", "value")
        app.value(die)

    def enter(position, bits):
        if position == 1:
            draw(1, 342, 3)
            app.back("Draw a new ticket")
        ticket, die = divmod(int(bits, 2), 6)
        draw(position, ticket + 1, die + 1)

    new_seed(app, VOID, "SeedPicker tickets", "Check the draws", enter)


def restore_letters(app):
    """12 words by their letters, with one mistyped and fixed in the review."""
    typed = LEGAL.replace("year", "yard").split()
    app.press("t")
    app.choose("Origo", "Restore Seed", "12 words", "Type the letters")
    for position, word in enumerate(typed[:-1], 1):
        app.on(f"Word {position}/12")
        app.word(word)
    # Only words that fit the checksum are offered, so any will do until the
    # fourth is right.
    app.on("Word 12/12")
    while app.screen["kind"] == "keyboard":
        app.key(next(key for key in app.screen["keys"] if key.isalpha()))
    app.press("s")
    app.choose("Review words", "04. yard")
    app.word("year")
    app.on("Review - fix a word")
    assert app.screen["confirm"] == "dim", "a mnemonic with a bad checksum can be accepted"
    app.choose("Review - fix a word", app.screen["items"][11])
    app.word("yellow")
    same("reviewed words", unnumbered(app.screen["items"]), LEGAL)
    app.accept("Review words")
    app.accept("Checksum valid")
    wallet_is(app, LEGAL)


def restore_numbers(app):
    """24 words by their numbers."""
    app.press("t")
    app.choose("Origo", "Restore Seed", "24 words", "Enter word numbers")
    for position, number in enumerate(verify.word_numbers(HAMSTER), 1):
        app.on(f"Word {position}/24")
        app.word_number(number)
    same("reviewed words", unnumbered(app.screen["items"]), HAMSTER)
    app.accept("Review words")
    app.accept("Checksum valid")
    wallet_is(app, HAMSTER)


def complete(app, mnemonic, item, method, enter_word):
    words = mnemonic.split()
    app.press("t")
    app.choose("Origo", "New Seed", "Complete checksum", item, method)
    for position, word in enumerate(words[:-1], 1):
        app.on(f"Word {position}/{len(words) - 1}")
        enter_word(word)
    app.flips("Coin flip", bits_of(mnemonic)[1])
    # Lines break anywhere, so the spaces at their ends are not shown.
    same("mnemonic", "".join(app.read("Completed mnemonic")).replace(" ", ""), mnemonic.replace(" ", ""))
    app.accept("Completed mnemonic")
    wallet_is(app, mnemonic)


def checksum_12(app):
    """Eleven words by their letters and seven flips."""
    complete(app, OZONE, "11 words + 7 coins", "Type the letters", app.word)


def checksum_24(app):
    """Twenty-three words by their numbers and three flips."""
    number = verify.words().index
    complete(
        app, VOID, "23 words + 3 coins", "Enter word numbers", lambda word: app.word_number(number(word) + 1)
    )


def passphrase(app):
    """A passphrase set, retyped after a mismatch, changed and removed."""

    def enter(text):
        app.choose("Derivation", app.screen["items"][0], "Enter passphrase")
        app.passphrase(text)
        shown = "".join(app.read(f"Passphrase, {len(text)} chars"))
        same("passphrase", shown.replace(" ", ""), text.replace(" ", ""))
        app.accept("Passphrase, ")
        app.accept("Confirm passphrase")

    open_wallet(app, LEGAL)
    app.choose("Wallet @", "Derivation")
    enter("TREZOR")
    app.passphrase("TREZOP")
    app.accept("Passphrase mismatch")
    app.passphrase("TREZOR")
    app.on("Derivation")
    same("row", app.screen["items"][0], "Passphrase: session only")
    app.back("Derivation")
    wallet_is(app, LEGAL, "TREZOR")
    # Every page of the keyboard, and a space.
    app.choose("Wallet @", "Derivation")
    enter("a B2~")
    app.passphrase("a B2~")
    app.back("Derivation")
    wallet_is(app, LEGAL, "a B2~")
    app.choose("Wallet @", "Derivation", "Passphrase: session only", "No passphrase")
    app.back("Derivation")
    wallet_is(app, LEGAL)


def account_key(app):
    """The account key in each form, as text and as QR, for two types."""

    def keys(purpose, account, forms):
        fingerprint, _, accounts = verify.addresses(ZERO, "", 0, account)
        app.choose("Wallet @", "Extended public key")
        same("key forms", app.screen["items"], [*forms, "Descriptor"])
        for form, name in forms.items():
            origin = f"[{fingerprint}/{purpose}'/0'/{account}']"
            app.choose("Extended public key", form)
            same(form, "".join(app.read(origin)), accounts[name])
            app.accept(origin)
            app.accept("QR export")
            title = f"BIP{purpose} {form}"
            same(f"{form} QR", app.bbqr(title), origin + accounts[name])
            app.back(title)
        descriptor = verify.descriptor(fingerprint, purpose, accounts[purpose], account)
        app.choose("Extended public key", "Descriptor")
        app.accept("Descriptor export")
        same("descriptor", "".join(app.read("Descriptor")), descriptor)
        app.accept("Descriptor")
        same("descriptor QR", app.bbqr("Descriptor"), descriptor)
        app.back("Descriptor")
        app.back("Extended public key")

    open_wallet(app, ZERO)
    keys(84, 0, {"xpub": 84, "zpub": "84z"})
    app.choose("Wallet @", "Derivation", "Type: Native SegWit", "Taproot (BIP86)")
    app.choose("Derivation", "Account: 0")
    app.number("Account", 12)
    app.back("Derivation")
    keys(86, 12, {"xpub": 86})


def addresses(app):
    """Addresses of every type, by row and by index."""

    def address(purpose, chain, index):
        return verify.addresses(ZERO, "", index, 0, chain)[1][purpose]

    def shows(purpose, chain, index):
        path = f"m/{purpose}'/0'/0'/{chain}/{index}"
        app.on(path, "qr")
        same(path, app.screen["text"], address(purpose, chain, index))
        if purpose == 86:
            # Too long to sit beside its code: the text follows it.
            same("view", app.screen["view"], "code")
            app.select("back")
            same(path, "".join(app.read(path)), address(purpose, chain, index))
        app.back(path)

    def row(purpose, chain, index):
        shown = app.screen["items"][index]
        whole = address(purpose, chain, index)
        number, start, end = re.fullmatch(r"\s*(\d+) (\w+)\.\.\.(\w+)", shown).groups()
        assert int(number) == index and whole.startswith(start) and whole.endswith(end), shown
        app.choose(f"m/{purpose}'/0'/0'/{chain}", shown)
        shows(purpose, chain, index)

    open_wallet(app, ZERO)
    app.choose("Wallet @", "Addresses", "Receive")
    row(84, 0, 0)
    row(84, 0, 4)
    app.choose("m/84'/0'/0'/0", "Go to index")
    app.number("Go to index", 9999)
    shows(84, 0, 9999)
    app.back("m/84'/0'/0'/0")
    app.choose("Wallet @", "Addresses", "Change")
    row(84, 1, 0)
    app.back("m/84'/0'/0'/1")

    current = "Native SegWit"
    for purpose, name in ((86, "Taproot"), (49, "Nested SegWit"), (44, "Legacy")):
        app.choose("Wallet @", "Derivation", f"Type: {current}", f"{name} (BIP{purpose})")
        app.back("Derivation")
        app.choose("Wallet @", "Addresses", "Receive")
        row(purpose, 0, 0)
        app.back(f"m/{purpose}'/0'/0'/0")
        current = name


def find_address(app):
    """An address looked up by its ending, on the change branch."""
    address = verify.addresses(ZERO, "", 23, 0, 1)[1][84]
    open_wallet(app, ZERO)
    app.choose("Wallet @", "Addresses", "Find by ending")
    app.address_ending(address[-6:])
    app.on("Find ...")
    while app.screen["kind"] == "tally":
        app.press("t")
    app.on("Found")
    same("where", app.screen["lines"][0], "Change, index 23")
    app.accept("Found")
    app.on("m/84'/0'/0'/1/23", "qr")
    same("address", app.screen["text"], address)


def back_new_seed(app):
    """Steps back through a new seed, 12 words from a D20. Past the first
    word, each lands one stage before with what was entered still there."""
    words, (made, loose) = LEGAL.split(), bits_of(LEGAL)

    def word_is(position):
        app.on(f"Word {position}/11", "text")
        same("word", app.screen["lines"][1].split()[1], words[position - 1])

    def roll(position):
        bits = made[position - 1]
        for face in (int(bits[:4], 2) + 1, int(bits[4:8], 2) + 1, 2 * int(bits[8:], 2) + 1):
            app.on(f"Word {position}/11, roll", "value")
            app.value(face)
        word_is(position)

    app.press("t")
    app.choose("Origo", "New Seed", "From entropy", "D20 dice", "12 words")
    app.accept("D20 dice")
    # The first roll of all: the intro, then each menu.
    app.on("Word 1/11, roll 1/3")
    app.value(BACKSPACE)
    for title in ("D20 dice", "Seed length", "Entropy source", "New Seed"):
        app.back(title)
    app.choose("Origo", "New Seed", "From entropy", "D20 dice", "12 words")
    app.accept("D20 dice")
    roll(1)
    # Asked whether to roll it again, and no.
    app.back("Word 1/11")
    app.back("Roll word 1 again?")
    word_is(1)
    app.accept("Word 1/11")
    # The first roll of a later word: the word before it, as it was.
    app.on("Word 2/11, roll 1/3")
    app.value(BACKSPACE)
    word_is(1)
    app.accept("Word 1/11")
    for position in range(2, 12):
        roll(position)
        app.accept(f"Word {position}/11")
    app.back("Check the rolls")
    word_is(11)
    app.accept("Word 11/11")
    same("reviewed words", unnumbered(app.read("Check the rolls")), " ".join(words[:-1]))
    app.accept("Check the rolls")
    app.on("Final bits 1/7", "tally")
    app.press("s")
    app.accept("Check the rolls")
    app.flips("Final bits", loose)
    app.accept("BIP39 words")
    app.back("Confirm backup")
    same("mnemonic", unnumbered(app.read("BIP39 words")), LEGAL)
    app.accept("BIP39 words")
    app.accept("Confirm backup")
    # The quiz: its first word, then its second.
    app.on("Word 2/12", "keyboard")
    app.key(BACKSPACE)
    app.accept("Confirm backup")
    app.word(words[1])
    app.on("Word 5/12", "keyboard")
    app.key(BACKSPACE)
    app.on("Word 2/12", "keyboard")
    for position in (2, 5, 8, 11, 12):
        app.on(f"Word {position}/12")
        app.word(words[position - 1])
    app.back("Backup confirmed")
    wallet_is(app, LEGAL)


def back_restore(app):
    """Steps back through a restore: 12 words by their letters, then by their
    numbers."""
    words, numbers = LEGAL.split(), verify.word_numbers(LEGAL)
    app.press("t")
    app.choose("Origo", "Restore Seed", "12 words", "Type the letters")
    app.on("Word 1/12", "keyboard")
    app.key(BACKSPACE)
    app.choose("Restore mnemonic", "12 words")
    app.back("Word entry")
    app.back("Restore mnemonic")
    app.choose("Origo", "Restore Seed", "12 words", "Type the letters")
    app.word(words[0])
    # A later word: the one before it, to be typed again.
    app.on("Word 2/12", "keyboard")
    app.key(BACKSPACE)
    for position, word in enumerate(words, 1):
        app.on(f"Word {position}/12")
        app.word(word)
    # The review: how the words are entered.
    app.back("Review words")
    app.choose("Word entry", "Enter word numbers")
    for position, number in enumerate(numbers, 1):
        app.on(f"Word {position}/12")
        app.word_number(number)
    # The verdict: the review, and a word opened there and left as it was.
    app.accept("Review words")
    app.back("Checksum valid")
    same("reviewed words", unnumbered(app.screen["items"]), LEGAL)
    app.choose("Review words", "04. year")
    app.on("Word 4/12", "digits")
    app.value(BACKSPACE)
    same("reviewed words", unnumbered(app.screen["items"]), LEGAL)
    app.accept("Review words")
    app.accept("Checksum valid")
    wallet_is(app, LEGAL)


def back_checksum(app):
    """Steps back through a checksum completion: 23 words by their numbers and
    three flips."""
    words, loose = VOID.split(), bits_of(VOID)[1]
    numbers = verify.word_numbers(VOID)
    app.press("t")
    app.choose("Origo", "New Seed", "Complete checksum", "23 words + 3 coins", "Enter word numbers")
    app.on("Word 1/23", "digits")
    app.value(BACKSPACE)
    app.choose("Complete checksum", "23 words + 3 coins")
    app.back("Word entry")
    app.back("Complete checksum")
    app.choose("New Seed", "Complete checksum", "23 words + 3 coins", "Enter word numbers")
    # A number finished by its fourth digit: that digit again.
    assert numbers[0] > 999
    for digit in str(numbers[0]):
        app.value(digit)
    app.back("Word 1/23")
    app.on("Word 1/23", "digits")
    same("digits kept", app.screen["text"][: app.screen["active"]], str(numbers[0])[:3])
    app.value(str(numbers[0])[3])
    app.accept("Word 1/23")
    app.on("Word 2/23", "digits")
    app.value(BACKSPACE)
    for position, number in enumerate(numbers[:-1], 1):
        app.on(f"Word {position}/23", "digits")
        app.word_number(number)
    # The first flip: the words.
    app.on("Coin flip 1/3")
    app.press("s")
    same("words", unnumbered(app.screen["items"]), " ".join(words[:-1]))
    app.accept("Review words")
    app.flips("Coin flip", loose)
    # The result: the last flip, with the ones before it.
    app.back("Completed mnemonic")
    app.on("Coin flip 3/3")
    app.flips("Coin flip", loose[-1])
    same("mnemonic", "".join(app.read("Completed mnemonic")).replace(" ", ""), VOID.replace(" ", ""))
    app.accept("Completed mnemonic")
    wallet_is(app, VOID)


def session_timeout(app):
    """Ten minutes with no press warn. Any button then returns to the same
    screen and does nothing else; silence restarts, on a screen with words."""

    def stays(key, timeouts=1):
        before = app.screen
        app.idle(timeouts)
        app.press(key)
        assert app.screen == before, f"after the warning the app shows: {describe(app.screen)}"

    open_wallet(app, LEGAL)
    for key in "pns":
        stays(key)
    app.choose("Wallet @", "Extended public key", "xpub")
    app.read("[")
    app.accept("[")
    app.accept("QR export")
    # The animated code wakes every second, so its ten minutes are counted.
    stays("s", 600)
    app.back("BIP84 xpub")
    app.back("Extended public key")
    app.choose("Wallet @", "Backup", "Words")
    stays("s")
    app.idle()
    app.press("t")
    same("end", app.ended, "restart")


def backup(app):
    """Every view of the backup, then the wallet erased."""
    words, numbers = LEGAL.split(), verify.word_numbers(LEGAL)
    open_wallet(app, LEGAL)
    app.choose("Wallet @", "Backup", "Words")
    same("words", unnumbered(app.read("BIP39 words")), LEGAL)
    app.back("BIP39 words")
    app.choose("Backup", "Numbers")
    same("numbers", unnumbered(app.read("BIP39 word numbers")), " ".join(f"{n:04}" for n in numbers))
    app.back("BIP39 word numbers")
    for layout in ("Simple grid", "Physical layout"):
        app.choose("Backup", "Stackbit 1248", layout)
        shown = app.read("Stackbit 1248")
        same(layout, list(zip(shown[::3], shown[1::3])), [(f"{n:04}", w) for n, w in zip(numbers, words)])
        app.back("Stackbit 1248")
    app.choose("Backup", "Compact SeedQR")
    app.accept("Compact SeedQR")
    views = []
    while app.screen["selected"] == "back":
        same("SeedQR", app.screen["hex"], verify.compact_seedqr_payload(LEGAL).hex())
        views.append(app.screen["view"])
        app.press("n")
    same("SeedQR views", views, ["code", "map"] + [f"region {i}" for i in range(1, 10)])
    app.back("Compact SeedQR")
    app.back("Backup")
    app.choose("Wallet @", "Erase and restart")
    same("end", app.ended, "restart")


FLOWS = {
    "new-seed-d6": new_seed_d6,
    "new-seed-d20": new_seed_d20,
    "new-seed-coins": new_seed_coins,
    "new-seed-tickets": new_seed_tickets,
    "restore-letters": restore_letters,
    "restore-numbers": restore_numbers,
    "checksum-12": checksum_12,
    "checksum-24": checksum_24,
    "passphrase": passphrase,
    "account-key": account_key,
    "addresses": addresses,
    "find-address": find_address,
    "backup": backup,
    "back-new-seed": back_new_seed,
    "back-restore": back_restore,
    "back-checksum": back_checksum,
    "session-timeout": session_timeout,
}


def walk(binary, name):
    """(transcript, error) of one flow."""
    app = App(binary)
    try:
        FLOWS[name](app)
        shown = app.transcript()
        app.close()
        return shown, None
    except AssertionError as error:
        return "\n".join(app.lines[-5:]), str(error)
    finally:
        app.process.kill()
        app.process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary")
    parser.add_argument("flows", nargs="*", metavar="flow", help="only these: " + ", ".join(FLOWS))
    parser.add_argument("--update", action="store_true", help="write the expected files")
    args = parser.parse_args()
    names = args.flows or list(FLOWS)
    if unknown := set(names) - set(FLOWS):
        parser.error("no such flow: " + ", ".join(sorted(unknown)))

    failed = False
    with ProcessPoolExecutor() as pool:
        for name, (shown, error) in zip(names, pool.map(partial(walk, args.binary), names)):
            path = EXPECTED / f"{name}.txt"
            if error:
                failed = True
                print(f"FAIL {name}: {error}\n  after:\n{shown}")
                continue
            if args.update:
                path.write_text(shown)
            expected = path.read_text() if path.exists() else ""
            if shown == expected:
                print("ok  ", name)
                continue
            failed = True
            print("FAIL", name)
            sys.stdout.writelines(
                difflib.unified_diff(expected.splitlines(True), shown.splitlines(True), str(path), "shown now")
            )
    if failed:
        print("If the change to the screens is meant, run this with --update and review the diff.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
