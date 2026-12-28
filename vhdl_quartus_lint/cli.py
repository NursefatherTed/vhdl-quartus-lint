"""CLI entrypoint for vhdl-quartus-lint."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

from vhdl_quartus_lint import __version__
from vhdl_quartus_lint.rules import LintFinding, lint_path


def _run_ghdl(target: Path) -> list[LintFinding]:
    ghdl = shutil.which("ghdl")
    if not ghdl:
        return [
            LintFinding(
                "WARN",
                "GHDL_MISSING",
                str(target),
                0,
                "`--ghdl` requested, but `ghdl` was not found on PATH.",
            )
        ]
    files = [target] if target.is_file() else sorted(
        list(target.rglob("*.vhd")) + list(target.rglob("*.vhdl"))
    )
    findings: list[LintFinding] = []
    for f in files:
        proc = subprocess.run(
            [ghdl, "-a", "--std=93", str(f)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout).strip().splitlines()[0]
            findings.append(LintFinding("ERROR", "GHDL_SYNTAX", str(f), 1, msg))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vhdl-lint",
        description="Pre-compile VHDL static linter for Quartus II 13.0sp1 (Cyclone II / Terasic DE1).",
    )
    parser.add_argument("target", type=Path, help="VHDL file (.vhd/.vhdl) or directory")
    parser.add_argument("--de1", action="store_true", help="Enable Terasic DE1 active-low reset check (QL004)")
    parser.add_argument("--ghdl", action="store_true", help="Also run `ghdl -a --std=93` if installed")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    args = parser.parse_args(argv)
    if not args.target.exists():
        print(f"Error: target not found: {args.target}", file=sys.stderr)
        return 2

    findings = lint_path(args.target, de1_mode=args.de1)
    if args.ghdl:
        findings.extend(_run_ghdl(args.target))

    if args.as_json:
        print(json.dumps([f.to_dict() for f in findings], indent=2))
    else:
        if not findings:
            print(f"[OK] No Quartus II VHDL lint issues found in {args.target}")
        else:
            for f in findings:
                loc = f":{f.line}" if f.line else ""
                print(f"[{f.severity}] {f.code} | {f.file}{loc}: {f.message}")

    return 1 if any(f.severity == "ERROR" for f in findings) else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
