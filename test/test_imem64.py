"""Pin-level contract tests for the 64-word IMEM build."""
import cocotb

from test import (Host, CTRL, EXEC, IM_ADDR, IM_HI, IM_LO, PC, STATUS, TX, VERSION,
                  assemble)
from test_dual_pio import CAPS, select


def execctrl(entry=0, bottom=0, top=31):
    return ((bottom & 31) | ((top & 31) << 5) | ((entry & 31) << 10) |
            ((bottom & 32) << 11) | ((top & 32) << 12) | ((entry & 32) << 13))


@cocotb.test()
async def imem64_banked_load_readback_reset_and_protection(dut):
    h = Host(dut)
    await h.reset()
    images = []
    for engine in (0, 1):
        await select(h, engine)
        assert await h.read(VERSION) == 0x22
        assert await h.read_word(CAPS) == 0x50490102
        assert await h.read_word(EXEC) == 0x000003e0
        await h.write_word(EXEC, 0xffffffff)
        assert await h.read_word(EXEC) == 0x0007ffff

        words = [(address * 0x0137) ^ (engine * 0x8080) for address in range(63)]
        words.append(assemble(f"wait 1, gpio, {engine}")[0])
        images.append(words)
        await h.load(words[:32])
        assert await h.read(IM_ADDR) == 32
        await h.load(words[32:63], 32)
        assert await h.read(IM_ADDR) == 63
        await h.write(IM_ADDR, 0xff)
        assert await h.read(IM_ADDR) == 63
        await h.write(IM_LO, words[63] & 255)
        await h.write(IM_HI, words[63] >> 8, held=5)
        assert await h.read(IM_ADDR) == 0

        await h.write_word(EXEC, execctrl(entry=63))
        await h.write(CTRL, 1)
        await h.load("halt", 63)
        assert await h.read(IM_ADDR) == 63
        assert await h.read(STATUS) & 7 == 3
        assert await h.read(PC) == 63
        await h.write(CTRL, 2)

    await h.reset()
    for engine, words in enumerate(images):
        await select(h, engine)
        assert await h.read_word(EXEC) == 0x000003e0
        assert await h.read(IM_ADDR) == 0
        assert [await h.read_instruction(address) for address in range(64)] == words


@cocotb.test()
async def imem64_sequential_pc_crosses_page_and_overflows(dut):
    h = Host(dut)
    for start, top in ((30, 63), (62, 61)):
        await h.reset()
        await h.load("set pins, 4\nset pins, 7", start)
        await h.load("set pins, 12\nhalt", (start + 2) % 64)
        await h.write_word(EXEC, execctrl(entry=start, top=top))
        await h.write(CTRL, 1)
        await h.tick(3)
        # START commits before the first SET. HALT keeps both the final pins and PC.
        assert h.samples[-5:] == [1, 4, 7, 12, 12]
        assert await h.read(STATUS) & 5 == 0
        assert await h.read(PC) == (start + 3) % 64


@cocotb.test()
async def imem64_upper_entry_and_wrap_have_no_tick_penalty(dut):
    h = Host(dut)
    await h.reset()
    await h.load("halt", 5)
    await h.load("set pins, 3\nset pins, 5\nset pins, 8", 37)
    await h.write_word(EXEC, execctrl(entry=38, bottom=37, top=39))
    await h.write(CTRL, 1)
    await h.tick(6)
    assert h.samples[-8:] == [1, 5, 8, 3, 5, 8, 3, 5]
    assert await h.read(STATUS) & 7 == 1


@cocotb.test()
async def imem64_jmp_stays_in_the_upper_page(dut):
    h = Host(dut)
    await h.reset()
    await h.load("halt", 3)
    await h.load(assemble("jmp target\nhalt\nhalt\ntarget: set pins, 14\nhalt",
                          imem64=True, origin=32), 32)
    await h.write_word(EXEC, execctrl(entry=32))
    await h.write(CTRL, 1)
    await h.tick(2)
    assert h.samples[-4:] == [1, 1, 14, 14]
    assert await h.read(STATUS) & 5 == 0
    assert await h.read(PC) == 36


@cocotb.test()
async def imem64_injected_jmp_uses_the_advanced_pc_page(dut):
    h = Host(dut)
    await h.reset()
    await h.load("halt", 3)
    await h.load("pull block\nmov exec, osr\nhalt", 30)
    await h.load("set pins, 16\nhalt", 35)
    await h.write_word(EXEC, execctrl(entry=30, top=63))
    await h.write_word(TX, assemble("jmp 3")[0])
    await h.write(CTRL, 1)
    await h.tick(4)
    assert h.samples[-6:] == [1, 1, 1, 1, 16, 16]
    assert await h.read(STATUS) & 5 == 0
    assert await h.read(PC) == 36


@cocotb.test()
async def imem64_out_and_mov_pc_take_six_bits(dut):
    h = Host(dut)
    for jump in ("out pc, 6", "mov pc, osr"):
        await h.reset()
        await h.load(f"pull block\n{jump}")
        await h.load("halt", 10)
        await h.load("set pins, 19\nhalt", 42)
        await h.write_word(EXEC, execctrl(top=1))
        await h.write_word(TX, 0x100 | 42)
        await h.write(CTRL, 1)
        await h.tick(3)
        assert h.samples[-5:] == [1, 1, 1, 19, 19]
        assert await h.read(STATUS) & 5 == 0
        assert await h.read(PC) == 43
