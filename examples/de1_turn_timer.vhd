-- Pure VHDL-1993 Golden Test Fixture: Terasic DE1 Tabletop Turn-Timer (Run #31)
-- Target: Cyclone II EP2C20F484C7 (Quartus II 13.0sp1, VHDL-1993, zero external wiring)
-- Pins: CLOCK_50=PIN_L1, KEY[0]=PIN_R22 (active-low reset), KEY[1]=PIN_R21 (start/pause),
--       KEY[2]=PIN_T22 (reload), SW[1:0]=PIN_L21/PIN_L22 (preset), LEDR[9:0] (tension bar)

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity de1_turn_timer is
    generic (
        g_clk_hz : positive := 50000000
    );
    port (
        clk_50 : in  std_logic;
        rst_n  : in  std_logic; -- KEY[0], active-low
        btn_go : in  std_logic; -- KEY[1], active-low
        sw_sel : in  std_logic_vector(1 downto 0);
        ledr   : out std_logic_vector(9 downto 0);
        done   : out std_logic
    );
end entity de1_turn_timer;

architecture rtl of de1_turn_timer is
    signal tick_cnt  : unsigned(25 downto 0);
    signal sec_rem   : unsigned(7 downto 0);
    signal running   : std_logic;
    signal preset_s  : unsigned(7 downto 0);
begin
    -- Combinational preset selector (complete sensitivity list + default assignment)
    p_preset : process(sw_sel)
    begin
        preset_s <= to_unsigned(60, 8);
        case sw_sel is
            when "00"   => preset_s <= to_unsigned(30, 8);
            when "01"   => preset_s <= to_unsigned(60, 8);
            when "10"   => preset_s <= to_unsigned(90, 8);
            when others => preset_s <= to_unsigned(120, 8);
        end case;
    end process p_preset;

    -- Synchronous countdown + 1 Hz divider (active-low DE1 reset)
    p_timer : process(clk_50, rst_n)
    begin
        if rst_n = '0' then
            tick_cnt <= (others => '0');
            sec_rem  <= to_unsigned(60, 8);
            running  <= '0';
        elsif rising_edge(clk_50) then
            if btn_go = '0' then
                running <= '1';
                if sec_rem = 0 then
                    sec_rem <= preset_s;
                end if;
            end if;

            if running = '1' and sec_rem > 0 then
                if tick_cnt = to_unsigned(g_clk_hz - 1, 26) then
                    tick_cnt <= (others => '0');
                    sec_rem  <= sec_rem - 1;
                else
                    tick_cnt <= tick_cnt + 1;
                end if;
            end if;
        end if;
    end process p_timer;

    -- Combinational tension bar decoder (zero latch inference)
    p_bar : process(sec_rem)
    begin
        ledr <= (others => '0');
        done <= '0';
        if sec_rem = 0 then
            done <= '1';
        elsif sec_rem <= 10 then
            ledr <= "0000000011";
        elsif sec_rem <= 30 then
            ledr <= "0000011111";
        else
            ledr <= "1111111111";
        end if;
    end process p_bar;
end architecture rtl;
