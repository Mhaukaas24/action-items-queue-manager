# Contributing

Thank you for helping improve the Action Items Queue Manager. This guide keeps changes small, reviewed, and safe for the people whose work the tool supports.

## Ground rules

1. **No real data.** Only synthetic items, Titles, Accounts, and Advisers belong in this repository. Never commit client information, credentials, or API keys.
2. **No sending.** The tool drafts Adviser alerts and never transmits them. A change that adds any outbound email or messaging function will not be accepted.
3. **Humans decide.** Status changes, claims, confirmations, and draft edits happen only through an Associate action. Components may suggest, but they may not decide.
4. **One alert per item.** Drafts are never combined, even for the same Adviser.

## Getting started

Follow the setup and test steps in the [README](README.md). All tests must pass before a change is proposed.

## Making a change

1. Create a branch named for the change, such as `feature/overlap-handling` or `fix/asterisk-parsing`.
2. Write or update a test from the requirement first, then the code.
3. Keep commits small, with a message that says what changed and why.
4. Update the README and `docs/` when behavior, configuration, or limits change.
5. Open a pull request that names the requirement IDs affected (for example FR-4 or NFR-1).

## AI-assisted changes

Generated code and text are candidates. Read them, run them, and correct them before they are kept. Add a short entry to [ai_interactions.md](ai_interactions.md) for any material AI assistance, including output that was revised or rejected.
