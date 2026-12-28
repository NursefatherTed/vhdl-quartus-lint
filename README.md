# vhdl-quartus-lint (v0.1.0)

Zero-dependency Python CLI for catching the top 5 Quartus II 13.0sp1 / Cyclone II (Terasic DE1) VHDL synthesis traps in `< 0.2s` before running a full Quartus compilation.

## Rules

| Code | Severity | What It Catches |
| :--- | :---: | :--- |
| **`QL001`** | `ERROR` | Mixing `ieee.numeric_std` with deprecated `ieee.std_logic_arith`, `std_logic_unsigned`, or `std_logic_signed`. |
| **`QL002`** | `WARN` | Incomplete sensitivity list in an unclocked (combinational) `process(...)` block. |
| **`QL003`** | `WARN` | Potential combinational latch inference (`if` without `else` or `case` without `when others =>` and no top-of-process default assignment). |
| **`QL004`** | `WARN` | *(Opt-in `--de1`)* Active-low reset signal (`key0`, `rst_n`, `reset_n`, `nreset`) checked against `'1'` instead of `'0'` on Terasic DE1 pushbuttons. |
| **`QL005`** | `ERROR` | Quartus II 13.0sp1 VHDL-1993 syntax incompatibility (`process(all)` VHDL-2008 syntax). |

## Quick Start

```bash
pip install -e ".[dev]"
vhdl-lint src/ --de1
vhdl-lint src/ --de1 --json
vhdl-lint src/ --ghdl   # Also runs `ghdl -a` if GHDL is on PATH
```

## Running Tests

```bash
pytest -v
```
