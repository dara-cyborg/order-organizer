from __future__ import annotations

import re
from decimal import Decimal

from .models import ParsedLine

_LINE_RE = re.compile(
    r"""
    ^\s*
    (?P<name>[^=:\n]+?)\s*[=:]\s*
    \$?\s*(?P<usd>\d+(?:\.\d+)?)\s*\$?\s*=\s*
    (?P<qty>\d+)\s*=\s*
    (?P<riel>\d[\d,]*)
    (?:\s+(?P<remark>\S.*?))?
    \s*$
    """,
    re.VERBOSE,
)


def parse_message_text(text: str) -> list[ParsedLine]:
    """Return one parsed record for each matching line in a message."""
    results: list[ParsedLine] = []
    for line_index, line in enumerate(text.splitlines()):
        match = _LINE_RE.match(line)
        if not match:
            continue

        name = " ".join(match["name"].split())
        qty = int(match["qty"])
        if not name or qty < 1:
            continue

        remark_tokens = match["remark"].split() if match["remark"] else []
        pp = any(token.strip(".,;:!?").lower() == "pp" for token in remark_tokens)
        remark_tokens = [
            token for token in remark_tokens if token.strip(".,;:!?").lower() != "pp"
        ]
        remark = " ".join(remark_tokens) or None

        results.append(
            ParsedLine(
                line_index=line_index,
                name=name,
                total_usd=Decimal(match["usd"]),
                qty=qty,
                total_riel=int(match["riel"].replace(",", "")),
                remark=remark,
                pp=pp,
            )
        )
    return results
