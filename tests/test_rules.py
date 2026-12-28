"""Automated pytest suite for vhdl-quartus-lint v0.1."""

from __future__ import annotations

from pathlib import Path

from vhdl_quartus_lint.cli import main
from vhdl_quartus_lint.rules import lint_vhdl_text

CLEAN_SYNC_VHDL = """
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity counter is
    port (
        clk   : in  std_logic;
        rst_n : in  std_logic;
        en    : in  std_logic;
        q     : out std_logic_vector(3 downto 0)
    );
end entity;

architecture rtl of counter is
    signal cnt : unsigned(3 downto 0);
begin
    process(clk, rst_n)
    begin
        if rst_n = '0' then
            cnt <= (others => '0');
        elsif rising_edge(clk) then
            if en = '1' then
                cnt <= cnt + 1;
            end if;
        end if;
    end process;
    q <= std_logic_vector(cnt);
end architecture;
"""


def test_clean_clocked_vhdl_passes():
    assert lint_vhdl_text(CLEAN_SYNC_VHDL, "counter.vhd", de1_mode=True) == []


def test_ql001_mixed_arithmetic_libraries():
    bad = """
    library ieee;
    use ieee.std_logic_1164.all;
    use ieee.numeric_std.all;
    use ieee.std_logic_unsigned.all;
    """
    codes = {f.code for f in lint_vhdl_text(bad, "mix.vhd")}
    assert "QL001" in codes


def test_ql002_and_ql003_combinational_traps():
    bad = """
    entity mux is
        port (
            a, b, sel : in std_logic;
            y : out std_logic
        );
    end entity;
    architecture rtl of mux is
    begin
        -- missing `b` from sensitivity list AND missing `else` -> latch
        process(a, sel)
        begin
            if sel = '1' then
                y <= a;
            elsif sel = '0' then
                y <= b;
            end if;
        end process;
    end architecture;
    """
    codes = {f.code for f in lint_vhdl_text(bad, "mux.vhd")}
    assert "QL002" in codes
    assert "QL003" in codes


def test_ql003_default_assignment_suppresses_latch_warning():
    safe = """
    entity mux is
        port (a, sel : in std_logic; y : out std_logic);
    end entity;
    architecture rtl of mux is
    begin
        process(a, sel)
        begin
            y <= '0';
            if sel = '1' then
                y <= a;
            end if;
        end process;
    end architecture;
    """
    assert lint_vhdl_text(safe, "safe_mux.vhd") == []


def test_ql004_de1_active_low_reset_flag():
    bad = """
    entity top is
        port (clk, rst_n : in std_logic; q : out std_logic);
    end entity;
    architecture rtl of top is
    begin
        process(clk, rst_n)
        begin
            if rst_n = '1' then
                q <= '0';
            elsif rising_edge(clk) then
                q <= '1';
            end if;
        end process;
    end architecture;
    """
    assert lint_vhdl_text(bad, "top.vhd", de1_mode=False) == []
    codes = {f.code for f in lint_vhdl_text(bad, "top.vhd", de1_mode=True)}
    assert "QL004" in codes


def test_ql005_process_all_rejected():
    bad = """
    architecture rtl of foo is
    begin
        process(all)
        begin
            null;
        end process;
    end architecture;
    """
    codes = {f.code for f in lint_vhdl_text(bad, "foo.vhd")}
    assert "QL005" in codes


def test_cli_exit_codes(tmp_path: Path):
    good = tmp_path / "good.vhd"
    good.write_text(CLEAN_SYNC_VHDL, encoding="utf-8")
    assert main([str(good), "--de1"]) == 0

    bad = tmp_path / "bad.vhd"
    bad.write_text("use ieee.numeric_std.all;\nuse ieee.std_logic_arith.all;\n", encoding="utf-8")
    assert main([str(bad), "--json"]) == 1


def test_ql002_comparison_lte_does_not_flag_output_target():
    # Regression test: `if x <= 10 then y <= '1';` must not treat `y` as read
    vhdl = """
    entity cmp_dec is
        port (sec_rem : in unsigned(7 downto 0); ledr : out std_logic_vector(1 downto 0));
    end entity;
    architecture rtl of cmp_dec is
    begin
        process(sec_rem)
        begin
            ledr <= "00";
            if sec_rem <= 10 then
                ledr <= "11";
            end if;
        end process;
    end architecture;
    """
    assert lint_vhdl_text(vhdl, "cmp_dec.vhd") == []
