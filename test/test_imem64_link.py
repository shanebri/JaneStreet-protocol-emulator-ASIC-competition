"""Run both upper-half programs with the link active."""
import cocotb

from test import Host, EXEC, OSR, PC, PINCTRL, STATUS, TX
from test_dual_pio import GROUP, OWNER, select
from test_engine_link import mode
from test_imem64 import execctrl


@cocotb.test()
async def imem64_link_transfers_between_upper_half_programs(dut):
    h = Host(dut)
    await h.reset()
    await mode(h, 1)
    await h.write_word(OWNER, 1 << 3)
    await h.write_word(PINCTRL, 2 << 17)
    await h.write_word(EXEC, 0x8000 | execctrl(entry=40, top=63))
    await h.write_word(TX, 0x89abcdef)
    await h.load(".sideset\npull block\nmov isr, osr\npush block side 1\nhalt", 40)

    await select(h, 1)
    await h.write_word(PINCTRL, (3 << 8) | (1 << 11))
    await h.write_word(EXEC, execctrl(entry=56, top=63))
    await h.load("set pins, 1\npull block\nset pins, 0\nhalt", 56)

    await h.write_word(GROUP, 3)
    await h.tick(6)
    # Both start on the first tick. The PUSH on tick 3 transfers on tick 4
    # and the consumer PULL retires on tick 5, so its output drops on tick 6.
    assert [sample & 12 for sample in h.samples[-8:]] == [0, 8, 8, 12, 12, 12, 4, 4]
    assert await h.read(STATUS) & 5 == 0
    assert await h.read(PC) == 59
    assert await h.read_word(OSR) == 0x89abcdef
    await select(h, 0)
    assert await h.read(STATUS) & 5 == 0
    assert await h.read(PC) == 43
