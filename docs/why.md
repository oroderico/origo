# Why Origo

What Origo is for, and the failure it is built to rule out.

## What it replaces

Almost everything a seed needs done to it is arithmetic. Turning dice into
words, finishing a checksum, deriving an account key, reading off the
addresses of a branch, working out which holes to punch in a metal plate —
none of it needs a network, a signing key, or a general-purpose computer. It
does need *somewhere to run*, and the usual answers each cost something:

- **By hand.** A mnemonic's final word is a checksum, so finishing a
  hand-rolled seed means a printed wordlist, a SHA256 you trust, and no
  arithmetic slips along the way. An account xpub is not reachable this way
  at all.
- **An offline PC.** A disk that remembers, a network stack one command away
  from up, and an operating system far too large to audit before you type a
  seed into it. "Offline" there is a claim about configuration, not about
  construction — and configuration is exactly what drifts.
- **An old phone.** The same, plus a baseband processor you cannot inspect
  and cannot prove is asleep.

Origo is a fourth answer: a development board costing about as much as lunch,
running firmware that does this arithmetic and has no facility for anything
else. It generates a 12- or 24-word mnemonic from dice, coins or SeedPicker's
paper tickets, a word at a time;
finishes a checksum from 11 or 23 words already known; validates a mnemonic
you already have; shows that mnemonic's master fingerprint, its BIP84, BIP86,
BIP49 or BIP44 account key — as `xpub`, as a SLIP-132 `ypub` or `zpub` where one
is defined, or
as a QR code — its output descriptor, and the first ten thousand addresses of
its receive or change branch; and exports a backup as words, as word numbers, as a
Stackbit 1248 punch pattern, or as a Compact SeedQR.

The difference is not that Origo is careful where a PC is careless. It is
that the things you would be trusting a PC *not* to do — write to a disk,
bring up a radio, run code you never audited — are absent from the build
rather than switched off within it. There is no filesystem, no persistence
partition, and no networking component anywhere in the build graph, so no
configuration change can turn one back on; putting one back would mean
editing the component list, which is visible in a diff.

What you trade is trusting this firmware instead, and the repository is
arranged so that you do not have to take that on faith: the build is
byte-for-byte reproducible, the linked surface is checked by
`tools/audit_origo_elf.py` on every build, and any seed the device produces
can be recomputed independently with `tools/origo_verify.py`. Those three are
what to verify before trusting it with anything; [Build, flash and
simulate](build.md) and [Verifying Origo](verify.md) describe each.

## Why

In late July 2026, attackers began draining wallets whose seeds had been
generated on Coldcard devices. The cause was a firmware integration error
dating to March 2021. A macro meant to leave out MicroPython's own RNG driver
was set to zero, but a guard checked only that it was defined, so seed
generation on Mk2, Mk3, Mk4, Mk5 and Q reached MicroPython's Yasmarang
software generator instead of the STM32's hardware RNG ([Coinkite's
postmortem](https://blog.coinkite.com/reports/coldcard-seed-generation-incident-postmortem-2026-11-23.pdf),
23 November 2026; [Block's
analysis](https://engineering.block.xyz/blog/predictable-rng-fallback-and-32-bit-reseed-in-coldcard-firmware),
30 July 2026).

| Seed generated on | Coinkite's estimate | Block's upper bound | Block, timers and call history known |
|---|---|---|---|
| Mk2, Mk3 (v4 before 4.2.0) | about 40 bits | under 2^40.7 | 2^0 |
| Mk4, Mk5, Q (before the fix) | about 72 bits | under 2^73.3 | at most 2^32 |

The target was 128 bits. Coinkite calls its figures internal estimates and
says the 72-bit one has not been independently established. Block's bounds
assume the chip's ID is known and, for Mk2 and Mk3, the RNG call history too.
They are loose ceilings, not security levels, and Block had not tested
exploitability in full. The newer models do better because they mix in 32 bits
derived from the secure elements.

Galaxy Research's Alex Thorn
[counted](https://x.com/intangiblecoins/status/2091852664388600079) 1,789.28
BTC taken from 8,865 addresses as of 24 August 2026, about $114.7M at the time
of the thefts. Coinkite's postmortem says no public total has been
established.

The error went unnoticed for over five years. Coinkite published fixed
firmware on 31 July, the day after identifying it. An update cannot repair a
seed already generated: [Coinkite's
advisory](https://blog.coinkite.com/coldcard-mk3-seed-generation-warning/)
tells affected owners to generate a new one and move their funds, except where
at least 50 fair, independent, private dice rolls were added when the seed was
created, and the words shown after them were used.

Origo exists to make that class of bug structurally impossible rather than
merely unlikely. There is no RNG-to-seed code path for a misconfigured build
flag to misroute in the first place: a mnemonic is a pure function of what the
human recorded by hand — dice, coins or tickets — and the device RNG plays no
part in it. Every method packs what was recorded straight into the entropy, a
word at a time, with no hash in between, so each word can be checked against
a printed table with no device at all; [Entropy](entropy.md) describes them.
A firmware regression that silently swapped the entropy source behind a device
owner's back, the same shape of bug as Coldcard's, has nothing to act on here:
stub the RNG out entirely and Origo generates the identical mnemonic.
