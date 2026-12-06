"""The tool has no way to transmit a message (NFR-2, FR-14)."""
import pathlib
import re

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
EVERYWHERE = r"\b(smtplib|imaplib|poplib|ftplib|telnetlib|sendmail|send_message)\b"
NETWORK = r"\b(requests|urllib\.request|http\.client|socket|httpx|aiohttp)\b"


def test_no_mail_code_in_source():
    for path in SRC.glob("*.py"):
        assert not re.search(EVERYWHERE, path.read_text(encoding="utf-8")), path.name


def test_network_code_only_in_ai_service():
    for path in SRC.glob("*.py"):
        if path.name == "ai_service.py":
            continue
        assert not re.search(NETWORK, path.read_text(encoding="utf-8")), path.name


def test_no_function_that_transmits():
    for path in SRC.glob("*.py"):
        assert not re.search(r"def\s+(send|transmit|deliver|email|mail|post)\w*",
                             path.read_text(encoding="utf-8")), path.name
