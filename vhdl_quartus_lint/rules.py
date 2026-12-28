"""Five high-precision VHDL lint rules for Quartus II 13.0sp1 / Terasic DE1."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

from vhdl_quartus_lint.parser import extract_processes, strip_comments_preserve_lines

VHDL_KEYWORDS = {
    "abs", "access", "after", "alias", "all", "and", "architecture", "array",
    "assert", "attribute", "begin", "block", "body", "buffer", "bus", "case",
    "component", "configuration", "constant", "disconnect", "downto", "else",
    "elsif", "end", "entity", "exit", "file", "for", "function", "generate",
    "generic", "group", "guarded", "if", "impure", "in", "inertial", "inout",
    "is", "label", "library", "linkage", "literal", "loop", "map", "mod",
    "nand", "new", "next", "nor", "not", "null", "of", "on", "open", "or",
    "others", "out", "package", "port", "postponed", "procedure", "process",
    "pure", "range", "record", "register", "reject", "rem", "report", "return",
    "rol", "ror", "select", "severity", "signal", "shared", "sla", "sll",
    "sra", "srl", "subtype", "then", "to", "transport", "type", "unaffected",
    "units", "until", "use", "variable", "wait", "when", "while", "with",
    "xnor", "xor", "std_logic", "std_logic_vector", "unsigned", "signed",
    "integer", "natural", "positive", "boolean", "true", "false",
    "to_unsigned", "to_signed", "to_integer", "resize", "conv_integer",
    "rising_edge", "falling_edge",
}

NUMERIC_STD_RE = re.compile(r"\buse\s+ieee\.numeric_std\b", re.I)
LEGACY_ARITH_RE = re.compile(r"\buse\s+ieee\.std_logic_(arith|unsigned|signed)\b", re.I)
SIGNAL_DECL_RE = re.compile(r"\b(?:signal|port)\b|\b([a-zA-Z_]\w*)\s*:\s*(?:in|out|inout|buffer)\b", re.I)
DECLARED_SIG_RE = re.compile(r"\bsignal\s+([^:]+):", re.I)
PORT_SIG_RE = re.compile(r"([a-zA-Z_]\w*(?:\s*,\s*[a-zA-Z_]\w*)*)\s*:\s*(?:in|out|inout|buffer)\b", re.I)
IDENT_RE = re.compile(r"\b([a-zA-Z_]\w*)\b")
ASSIGN_LHS_RE = re.compile(r"([a-zA-Z_]\w*)(?:\s*\([^)]*\))?\s*<=", re.I)
DE1_ACTIVE_LOW_RE = re.compile(
    r"\b((?:key0|key\s*\(\s*0\s*\)|rst_n|reset_n|nreset|nrst))\s*=\s*'1'",
    re.I,
)


@dataclass(frozen=True)
class LintFinding:
    severity: str  # "ERROR" | "WARN"
    code: str
    file: str
    line: int
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def _collect_declared_signals(cleaned: str) -> set[str]:
    names: set[str] = set()
    for m in DECLARED_SIG_RE.finditer(cleaned):
        for part in m.group(1).split(","):
            tok = part.strip().lower()
            if tok:
                names.add(tok)
    for m in PORT_SIG_RE.finditer(cleaned):
        for part in m.group(1).split(","):
            tok = part.strip().lower()
            if tok:
                names.add(tok)
    return names


def _extract_rhs_identifiers(body: str) -> set[str]:
    """Return identifiers read on RHS of assignments or inside conditions (excluding pure LHS targets)."""
    read_ids: set[str] = set()
    # Strip string/char literals so '0', "1010" don't confuse scanner
    no_lit = re.sub(r"'[^']*'|\"[^\"]*\"", " ", body)
    # Split on ';' as well as control-flow boundaries (`then`, `else`, `loop`, `=>`) so
    # comparison `<=` in `if x <= 10 then y <= '1';` is never mistaken for signal assignment.
    for chunk in re.split(r";|\bthen\b|\belse\b|\bloop\b|=>", no_lit, flags=re.I):
        if "<=" in chunk and not re.search(r"\b(?:if|elsif|while|when)\b", chunk, re.I):
            lhs, rhs = chunk.split("<=", 1)
            # Inside LHS, only index expressions inside (...) are read; base target is written
            for idx_expr in re.findall(r"\(([^)]*)\)", lhs):
                for ident in IDENT_RE.findall(idx_expr):
                    read_ids.add(ident.lower())
            for ident in IDENT_RE.findall(rhs):
                read_ids.add(ident.lower())
        else:
            for ident in IDENT_RE.findall(chunk):
                read_ids.add(ident.lower())
    return {x for x in read_ids if x not in VHDL_KEYWORDS}


def _extract_assigned_targets(body: str) -> set[str]:
    """Collect signal names actually assigned via `<=` (ignoring `<=` comparisons in conditions)."""
    targets: set[str] = set()
    no_lit = re.sub(r"'[^']*'|\"[^\"]*\"", " ", body)
    for chunk in re.split(r";|\bthen\b|\belse\b|\bloop\b|=>", no_lit, flags=re.I):
        if "<=" in chunk and not re.search(r"\b(?:if|elsif|while|when)\b", chunk, re.I):
            for m in ASSIGN_LHS_RE.finditer(chunk):
                targets.add(m.group(1).lower())
    return targets


def _has_top_default_assignments(body: str) -> set[str]:
    """Collect signals assigned before the first `if` or `case` in a process body."""
    m_ctrl = re.search(r"\b(if|case)\b", body, re.I)
    prefix = body[: m_ctrl.start()] if m_ctrl else body
    return _extract_assigned_targets(prefix)


def lint_vhdl_text(source: str, filename: str, *, de1_mode: bool = False) -> list[LintFinding]:
    findings: list[LintFinding] = []
    cleaned = strip_comments_preserve_lines(source)
    declared = _collect_declared_signals(cleaned)

    # QL001: Mixed ieee.numeric_std and legacy std_logic_arith/unsigned/signed
    m_num = NUMERIC_STD_RE.search(cleaned)
    m_leg = LEGACY_ARITH_RE.search(cleaned)
    if m_num and m_leg:
        line_no = cleaned.count("\n", 0, m_leg.start()) + 1
        findings.append(
            LintFinding(
                "ERROR",
                "QL001",
                filename,
                line_no,
                "Mixed `ieee.numeric_std` and legacy `ieee.std_logic_arith/unsigned/signed` in the same file.",
            )
        )

    processes = extract_processes(cleaned)
    for proc in processes:
        # QL005: VHDL-2008 `process(all)` unsupported in Quartus II 13.0sp1 VHDL-1993 default mode
        if proc.sensitivity_raw and proc.sensitivity_raw.lower() == "all":
            findings.append(
                LintFinding(
                    "ERROR",
                    "QL005",
                    filename,
                    proc.start_line,
                    "`process(all)` is VHDL-2008 syntax and fails under Quartus II 13.0sp1 default VHDL-1993 mode.",
                )
            )
            continue

        # QL002: Incomplete sensitivity list on unclocked combinational process
        if not proc.is_clocked and proc.sensitivity_raw is not None:
            sens_set = set(proc.sensitivity_signals)
            read_sigs = _extract_rhs_identifiers(proc.body)
            # Only flag identifiers that are actually declared ports/signals in this file
            missing = sorted((read_sigs & declared) - sens_set)
            if missing:
                findings.append(
                    LintFinding(
                        "WARN",
                        "QL002",
                        filename,
                        proc.start_line,
                        f"Combinational process sensitivity list is missing read signal(s): {', '.join(missing)}.",
                    )
                )

        # QL003: Potential latch inference in unclocked process
        if not proc.is_clocked:
            defaults = _has_top_default_assignments(proc.body)
            all_targets = _extract_assigned_targets(proc.body)
            uncovered_targets = all_targets - defaults

            if uncovered_targets:
                has_if = bool(re.search(r"\bif\b", proc.body, re.I))
                has_else = bool(re.search(r"\belse\b", proc.body, re.I))
                if has_if and not has_else:
                    findings.append(
                        LintFinding(
                            "WARN",
                            "QL003",
                            filename,
                            proc.start_line,
                            f"Combinational `if` without `else` (and no default assignment for {', '.join(sorted(uncovered_targets))}) may infer a latch.",
                        )
                    )

                has_case = bool(re.search(r"\bcase\b", proc.body, re.I))
                has_when_others = bool(re.search(r"\bwhen\s+others\s*=>", proc.body, re.I))
                if has_case and not has_when_others:
                    findings.append(
                        LintFinding(
                            "WARN",
                            "QL003",
                            filename,
                            proc.start_line,
                            f"Combinational `case` without `when others =>` (and no default assignment for {', '.join(sorted(uncovered_targets))}) may infer a latch.",
                        )
                    )

    # QL004: Opt-in Terasic DE1 active-low reset polarity check
    if de1_mode:
        for m in DE1_ACTIVE_LOW_RE.finditer(cleaned):
            line_no = cleaned.count("\n", 0, m.start()) + 1
            findings.append(
                LintFinding(
                    "WARN",
                    "QL004",
                    filename,
                    line_no,
                    f"Active-low DE1 reset `{m.group(1)}` is compared to `'1'` (Terasic DE1 KEY pushbuttons are active-low `'0'`).",
                )
            )

    return findings


def lint_path(target: Path, *, de1_mode: bool = False) -> list[LintFinding]:
    files = [target] if target.is_file() else sorted(
        list(target.rglob("*.vhd")) + list(target.rglob("*.vhdl"))
    )
    findings: list[LintFinding] = []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        findings.extend(lint_vhdl_text(text, str(f), de1_mode=de1_mode))
    return findings
