# Working on Origo

Rules for Claude. Scope, code style, tests and commit messages are set in
CONTRIBUTING.md and not repeated here. The maintainer decides; a new rule enters
this file only with their approval.

@CONTRIBUTING.md

## Never

- Put anything but what the reader rolled, flipped, drew or typed in the seed
  path: no device RNG, no hash between the entries and the words, no estimate of
  their quality.
- Add a dependency, an entropy source, a derivation path or a screen without an
  issue the maintainer has agreed to.
- Loosen `tools/audit_origo_elf.py`, a compiler warning or a test to make a
  change pass. If the check is wrong, say so in the PR and let the maintainer
  decide.
- Use a real mnemonic, passphrase, roll or funded address, anywhere. Public test
  vectors only.
- Open a public issue or PR for a vulnerability. Tell the maintainer, and see
  [SECURITY.md](SECURITY.md).
- Merge, push to `main`, tag or publish a build without the maintainer's
  explicit yes for that one action.

## Issues and pull requests

- No PR without an issue, however small. The issue states the problem and ends
  with **Done when**, a list someone else can check.
- One issue, one small PR, from a branch off `main`. The first line is
  `Closes #N`, or `Part of #N` when something is left, and the PR says what.
- Before starting, check that no open PR or branch already covers the issue.
- Something found along the way gets its own issue, not extra commits.
- A change in behaviour updates the docs in the same PR. A change to a screen
  shows it, drawn by `origo-replay`.
- Sessions working at the same time each use their own `git worktree`.
- After the merge, delete the branch.

Write code, docs, issues and PRs in English. Talk to the maintainer in Brazilian
Portuguese, briefly.

## Saying what was verified

Every PR reports these separately, with what was not done stated as not done:

1. **Host:** the C tests, the sanitizer build and the Python tests.
2. **Firmware:** built twice, compared and audited with ESP-IDF 5.5.4, here or
   in CI.
3. **Board:** only what the maintainer reports having seen on a T-Display. Never
   claim this one yourself; ask for it when a change touches the display driver,
   the buttons, the backlight, timing or a QR code.

A fix comes with a test that fails without it; say that you saw it fail. When a
refactor should change no screen, compare `origo-replay` output before and after.

Take care with anything that holds a secret: every buffer is wiped with
`seedtool_zero` on every way out. The test for this matches buffer names, so a
new kind of secret needs its name added to `SECRET_BUFFER_NAMES`.

## Reviewing

Before asking for a merge, review the PR in a fresh session, one that did not
write it. Try to break the change, not only read the diff. Run the tests on the
commit under review and walk the flow it touches, including going back, a
timeout, and both 12 and 24 words. Check the seed path, the wiping and the docs.

Show the result to the maintainer and post it only with their yes, as a PR
comment that starts with `Review` and names the commit. Order findings by
impact, each with file, line, how to trigger it and what happens. If there are
none, say what was tested and what was not. A PR with an open finding is not
merged until the maintainer decides. Claude reviewing Claude is not an
independent review; never describe it as one.

## Attribution

Claude is not credited as author, co-author, contributor or reviewer: no
`Co-Authored-By` line for an AI, no "Generated with" footer. Commit with the git
identity already configured. Issues, PRs and their comments do not sign as
Claude either.
