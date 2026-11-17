"""Drive a PS/2 peer at the FPGA pads and score through the actual UART bridge."""
import cocotb
from cocotb.triggers import Timer

from test_bringup_extended import start
from bringup.ps2 import PROGRAM, configure_receiver, receive_with_sender
from bringup.stress import levels
from pio_host import PIOHost
from pioasm import assemble


def frame_bits(value, fault='V'):
    parity = 1 ^ (value.bit_count() & 1)
    return [int(fault == 'S'), *[(value >> i) & 1 for i in range(8)],
            parity ^ (fault == 'P'), int(fault != 'T')]


async def send_bits(dut, bits, half_clock_us=30):
    for bit in bits:
        await Timer(15, unit='us')
        data_low = int(not bit)
        dut.i2c_target_low.value = data_low  # The shared fixture can pull JC1/JC2 low.
        await Timer(half_clock_us - 15, unit='us')
        dut.i2c_target_low.value = data_low | 2
        await Timer(half_clock_us, unit='us')
        dut.i2c_target_low.value = data_low
    await Timer(half_clock_us, unit='us')
    dut.i2c_target_low.value = 0


@cocotb.test()
async def ps2_accept_reject_and_recover_on_both_engines(dut):
    io = await start(dut)
    assert await io.require_v2() == 2
    records = []

    async def send(sequence, value, fault):
        await send_bits(dut, frame_bits(value, fault), (30, 35, 50)[sequence % 3])

    await receive_with_sender(io, send, records.append)
    assert len(records) == 24
    for engine in (0, 1):
        cases = [record for record in records if record['engine'] == engine]
        assert [case['status'] for case in cases] == ['PASS'] * 12
        assert [case['observed']['irq'] for case in cases if case['frame'] != 'V'] == [1, 1, 2, 4]


@cocotb.test()
async def ps2_five_frames_overflow_and_resume(dut):
    io = await start(dut)
    host = PIOHost(io)
    words = assemble(PROGRAM.read_text())
    payload = (0x00, 0xff, 0x2d, 0x80, 0x5b)
    for index in (0, 1):
        engine = host.engine(index)
        await configure_receiver(engine, words)
        await engine.write(0, 1)

        for value in payload:
            await send_bits(dut, frame_bits(value))

        assert await levels(engine) == (0, 4)
        assert await engine.read(13) == 1 << 2  # Nonblocking PUSH dropped the fifth byte.
        assert await engine.read(12) == 0
        assert [await engine.read_word(9) for _ in range(4)] == list(payload[:4])
        assert await levels(engine) == (0, 0)

        await send_bits(dut, frame_bits(0xa6))
        assert await levels(engine) == (0, 1)
        assert await engine.read_word(9) == 0xa6
        assert await levels(engine) == (0, 0)
        assert await engine.read(13) == 1 << 2  # The overflow stays sticky across recovery.
        await engine.write(0, 0x22)


@cocotb.test()
async def ps2_restart_after_truncated_frame(dut):
    io = await start(dut)
    host = PIOHost(io)
    words = assemble(PROGRAM.read_text())
    for index in (0, 1):
        engine = host.engine(index)
        await configure_receiver(engine, words)
        await engine.write(0, 1)
        idle_pc = await engine.read(8)

        await send_bits(dut, frame_bits(0x35)[:4])
        assert await io.sample_pads() == {'inputs': 15, 'oe': 0}
        assert await engine.read(1) == 0x13  # Running, stalled, RX empty.
        assert await engine.read(8) != idle_pc
        assert await levels(engine) == (0, 0)
        assert await engine.read(12) == 0

        await engine.write(0, 1)
        assert await engine.read(8) == idle_pc
        await send_bits(dut, frame_bits(0xc3))
        assert await levels(engine) == (0, 1)
        assert await engine.read_word(9) == 0xc3
        assert await levels(engine) == (0, 0)
        assert await engine.read(12) == 0
        assert await engine.read(13) == 0
        await engine.write(0, 0x22)
