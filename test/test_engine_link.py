"""Package-pin tests for the opt-in link, usable with RTL and functional gates."""
import cocotb

from test import Host, CTRL, DATA_ADDR, DEBUG, EXEC, LEVEL, OSR, PC, PINCTRL, RX, STATUS, TX
from test_dual_pio import GROUP, OWNER, select

LINK_MODE = 0x1f
LINK_CAPABLE = 1 << 31
RELAY = 'pull block\nmov isr, osr\npush block\njmp 0'


async def mode(h, value, *, accepted=True):
    await h.write_word(LINK_MODE, value)
    assert await h.read_word(LINK_MODE) == LINK_CAPABLE | (value if accepted else 1 - value)


@cocotb.test()
async def link_exact_empty_latency_and_disable(dut):
    h = Host(dut)
    await h.reset()
    assert await h.read_word(LINK_MODE) == LINK_CAPABLE
    await mode(h, 1)
    await h.write_word(OWNER, 1 << 3)
    await h.write_word(PINCTRL, 2 << 17)
    await h.write_word(EXEC, 0x83e0)
    await h.write_word(TX, 0x89abcdef)
    await h.load('.sideset\npull block\nmov isr, osr\npush block side 1\nhalt')
    await select(h, 1)
    assert await h.read_word(LINK_MODE) == LINK_CAPABLE | 1
    await h.write_word(PINCTRL, (3 << 8) | (1 << 11))
    await h.load('pull block\nset pins, 1\nhalt')
    await h.write_word(TX, 0xdeadbeef)
    assert await h.read(LEVEL) == 0
    await h.write_word(GROUP, 3)
    # DATA_3's final strobe gap is the first instruction edge. Two edges
    # later Engine 0 marks its PUSH with pin 2 while Engine 1 waits to PULL.
    await h.tick(2)
    assert h.samples[-1] & 12 == 4
    dut.ena.value = 0
    await h.tick(5)
    assert all(sample & 12 == 4 for sample in h.samples[-5:])
    dut.ena.value = 1
    await h.tick(3)
    # Transfer, PULL, then SET. A bypass or an extra pipeline clock would
    # change this exact package-pin trace.
    assert [sample & 12 for sample in h.samples[-3:]] == [4, 4, 12]
    assert await h.read_word(OSR) == 0x89abcdef
    await mode(h, 0)
    await h.write_word(TX, 0x76543210)
    assert await h.read(LEVEL) == 1


@cocotb.test()
async def link_fifo_backpressure_order_and_host_ownership(dut):
    h = Host(dut)
    await h.reset()
    words = [0xc7610023 ^ (index * 0x11392b7) for index in range(10)]
    await select(h, 1)
    await h.write_word(TX, 0xfeedface)
    await mode(h, 1, accepted=False)  # Existing TX1 data cannot be adopted.
    await h.write(CTRL, 4)
    await mode(h, 1)
    await h.load(RELAY)
    await select(h, 0)
    await h.write_word(PINCTRL, 2 << 17)
    await h.write_word(EXEC, 0x83e0)
    await h.load('.sideset\npull block side 0\nmov isr, osr\npush block\njmp 0 side 1')
    await h.write(CTRL, 1)
    await mode(h, 0, accepted=False)  # Both link queues are still empty.
    for word in words:
        await h.write_word(TX, word)
    await h.tick(8)
    assert await h.read(LEVEL) == 0x41  # Four RX words and one more TX word.
    assert await h.read(PC) == 2        # The ninth word is blocked in PUSH.
    assert await h.read(STATUS) & 3 == 3
    assert await h.read_word(RX) == 0
    assert await h.read(LEVEL) == 0x41
    assert await h.read(DEBUG) == 0
    await h.write(CTRL, 2)
    await mode(h, 0, accepted=False)    # Stopped, but both link queues are full.
    await select(h, 1)
    assert await h.read(LEVEL) == 4
    await h.write_word(TX, 0xffffffff)
    assert await h.read(DEBUG) == 0
    # Start the consumer and resume the producer at its blocked PUSH.
    await h.write_word(GROUP, 2 | (1 << 4))
    # On the first tick, the full TX1 pops and E0 cannot yet advance. On
    # the second tick, RX0 transfers and accepts E0's PUSH while full. The
    # producer marks that PUSH on the third tick, at the following JMP.
    assert h.samples[-1] & 4 == 0
    await h.tick(2)
    assert [sample & 4 for sample in h.samples[-2:]] == [0, 4]
    received = []
    for _ in words:
        for _ in range(20):
            if await h.read(LEVEL) >> 4:
                break
        else:
            raise AssertionError('forwarded word did not arrive')
        received.append(await h.read_word(RX))
    assert received == words
    assert await h.read(LEVEL) == 0
    assert await h.read(DEBUG) == 0
    await h.write_word(GROUP, (3 << 2) | (3 << 8))
    await mode(h, 0)
    await select(h, 0)
    await h.write_word(TX, 0x12345678)
    await h.write(CTRL, 1)
    await h.tick(8)
    assert await h.read_word(RX) == 0x12345678
    await h.reset()
    assert await h.read_word(LINK_MODE) == LINK_CAPABLE


@cocotb.test()
async def link_clear_suppresses_transfer_on_commit_edge(dut):
    h = Host(dut)
    for target in (0, 1):
        await h.reset()
        await mode(h, 1)
        await h.write_word(PINCTRL, 2 << 17)
        await h.write_word(EXEC, 0x83e0)
        await h.write_word(TX, 0xb190ade2)
        await h.load('.sideset\npull block\nmov isr, osr\nwait 1, gpio, 0\npush block side 1\nhalt')
        await h.write(CTRL, 1)
        await h.write(DATA_ADDR, GROUP)
        await h.write(6, (1 << 2) if target == 0 else 0)
        await h.write(7, 1 << target)
        await h.write(9, 0)
        h.control(0x1a)
        dut.uio_in.value = 0
        await h.tick()  # Only DATA_3's low nibble has been accepted.
        h.inputs = 1
        h.control(0x0a)
        for _ in range(8):
            await h.tick()
            if h.samples[-1] & 4:
                break
        else:
            raise AssertionError('producer did not push')
        h.control(0x1a)
        await h.tick()  # Commit clear on the first edge eligible to transfer.
        # Observe each queue directly on the byte bus's next legal transaction.
        # RX0 clear must discard the word completely. TX1 clear must leave it
        # at the source for delivery once the clear edge has passed.
        h.control(0x0a)
        await h.tick()
        await select(h, 1)
        assert await h.read(LEVEL) == (1 if target == 1 else 0)
        if target == 1:
            await h.load('pull block\nhalt')
            await h.write(CTRL, 1)
            await h.done()
            assert await h.read_word(OSR) == 0xb190ade2
        await select(h, 0)
        assert await h.read(LEVEL) == 0
