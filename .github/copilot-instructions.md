# Project instructions for Copilot

This project is a Streamlit prototype that orders a Clearing House action-item queue into department worklists for an Introducing Broker-Dealer. Read `README.md` and `docs/design-decisions.md` before writing code.

## Rules that must never be broken

- No code may send a message to anyone. Do not import or use `smtplib`, `imaplib`, `requests`, `urllib.request`, `http.client`, or `socket`. Only `src/ai_service.py` may ever talk to a network.
- Use only synthetic data from `data/`. Never add real names, accounts, keys, or credentials.
- Components may suggest. Only a human Associate decides. No function changes an item's case status, claims an item, or confirms a suggestion on its own.
- One alert draft per item. Never combine items.

## Code conventions

- Python 3.10 or newer. Use the standard library (`csv`, `dataclasses`, `datetime`, `pathlib`, `re`) unless told otherwise. Do not add packages.
- Type hints on every public function and a one-line docstring.
- Small modules, one per component, in `src/`. Names are listed in `README.md`.
- Dates are `datetime` objects. The export format is `MM/DD/YYYY`.
- Do not edit anything in `tests/` or `data/`. Tests define the required behavior. If a test looks wrong, say so instead of changing it.
- Run `python -m pytest -q` after each change and report the result.
