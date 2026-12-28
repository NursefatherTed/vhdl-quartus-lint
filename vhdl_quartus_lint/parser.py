"""Lightweight comment-stripping and block extraction for VHDL files."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ProcessBlock:
    start_line: int
    sensitivity_raw: str | None  # None when process has no sensitivity list
    sensitivity_signals: tuple[str, ...]
    body: str
    is_clocked: bool


CLOCK_RE = re.compile(r"\b(rising_edge|falling_edge)\s*\(|'event\b", re.I)
PROCESS_START_RE = re.compile(
    r"(?:^|[\s;])(?:[a-zA-Z_]\w*\s*:\s*)?process\b(?:\s*\(([^)]*)\))?",
    re.I | re.M,
)
END_PROCESS_RE = re.compile(r"\bend\s+process\b[^;]*;", re.I)


def strip_comments_preserve_lines(source: str) -> str:
    """Strip VHDL `--` line comments while preserving exact line numbers."""
    out_lines: list[str] = []
    for line in source.splitlines():
        in_str = False
        cleaned = []
        i = 0
        while i < len(line):
            ch = line[i]
            if ch == '"':
                in_str = not in_str
                cleaned.append(ch)
                i += 1
            elif not in_str and ch == "-" and i + 1 < len(line) and line[i + 1] == "-":
                break
            else:
                cleaned.append(ch)
                i += 1
        out_lines.append("".join(cleaned))
    return "\n".join(out_lines)


def extract_processes(cleaned_source: str) -> list[ProcessBlock]:
    """Extract all `process ... end process;` blocks with 1-based start line numbers."""
    blocks: list[ProcessBlock] = []
    pos = 0
    while True:
        m_start = PROCESS_START_RE.search(cleaned_source, pos)
        if not m_start:
            break
        m_end = END_PROCESS_RE.search(cleaned_source, m_start.end())
        if not m_end:
            break

        start_line = cleaned_source.count("\n", 0, m_start.start()) + 1
        sens_raw = m_start.group(1)
        if sens_raw is not None:
            sens_signals = tuple(
                s.strip().lower() for s in sens_raw.split(",") if s.strip()
            )
        else:
            sens_signals = ()

        body_raw = cleaned_source[m_start.end() : m_end.start()]
        # Slice after `begin` if present so variable/constant declarations aren't treated as body
        m_begin = re.search(r"\bbegin\b", body_raw, re.I)
        body = body_raw[m_begin.end() :] if m_begin else body_raw
        is_clocked = bool(CLOCK_RE.search(body))

        blocks.append(
            ProcessBlock(
                start_line=start_line,
                sensitivity_raw=sens_raw.strip() if sens_raw is not None else None,
                sensitivity_signals=sens_signals,
                body=body,
                is_clocked=is_clocked,
            )
        )
        pos = m_end.end()
    return blocks
