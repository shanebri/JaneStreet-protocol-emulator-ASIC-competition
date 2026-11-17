"""Exercise the PIO PS/2 receiver with the Nano 33 IoT open-drain peer."""
import asyncio
from pathlib import Path

from bringup.concurrent_protocols import TracedPort, port_key
from bringup.scenarios import equal, load
from bringup.stress import check, levels
from pio_host import CAPABILITIES, DUAL_CAPABILITIES, PIOHost
from pioasm import assemble
from spi_hardware.check_spi import wait_reply

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT/'examples/ps2_rx.asm'
SKETCH = Path(__file__).with_name('nano33iot_ps2_peer')/'nano33iot_ps2_peer.ino'
CONFIG = ((0x10, 3), (0x11, 0x03e0), (0x13, 1), (0x16, 0x02040001))
FAULT_IRQ = {'V': 0, 'P': 1, 'T': 2, 'S': 4}
# Use both parity values and check that a valid frame follows each rejection.
FRAMES = ((0x00, 'V'), (0xff, 'V'), (0x55, 'V'), (0xaa, 'V'),
          (0x00, 'P'), (0x1c, 'V'), (0x80, 'P'), (0xf0, 'V'),
          (0xa6, 'T'), (0x01, 'V'), (0x5b, 'S'), (0x80, 'V'))


async def configure_receiver(engine, words):
    equal(await engine.read(15), 0x21, 'host VERSION')
    equal(await engine.read_word(CAPABILITIES), DUAL_CAPABILITIES, 'dual capabilities')
    await load(engine, words)
    async with engine.transaction() as bus:
        for address, word in enumerate(words):
            await bus.write(2, address)
            observed = (await bus.read(3)) | ((await bus.read(4)) << 8)
            equal(observed, word, f'PS/2 instruction {address}')
    for selector, value in CONFIG:
        await engine.write_word(selector, value)


async def receive_with_sender(io, send, emit):
    """Load and run the same receiver on each engine using the shared pad inputs."""
    words = assemble(PROGRAM.read_text())
    await io.reset()
    host = PIOHost(io)
    for index in (0, 1):
        engine = host.engine(index)
        await configure_receiver(engine, words)

        try:
            await engine.write(0, 1)
            pads = await io.sample_pads()
            equal(pads['inputs'] & 3, 3, 'PS/2 DATA/CLK idle high (check JC1/JC2 pull-ups)')
            equal(pads['oe'] & 3, 0, 'PS/2 receiver pads released')
            equal(await engine.read(8), 1, 'receiver waiting for first falling edge')
            for sequence, (value, fault) in enumerate(FRAMES, start=index * len(FRAMES)):
                await send(sequence, value, fault)
                status = await engine.read(1)
                tx_count, rx_count = await levels(engine)
                words_received = [await engine.read_word(9) for _ in range(rx_count)]
                irq = await engine.read(12)
                pads = await io.sample_pads()
                observed = dict(rx=words_received, tx_count=tx_count, irq=irq,
                                debug=await engine.read(13), pc=await engine.read(8),
                                status=status, idle=pads['inputs'] & 3, oe=pads['oe'] & 3)
                expected = dict(rx=[value] if fault == 'V' else [], tx_count=0, irq=FAULT_IRQ[fault],
                                debug=0, pc=1, status=0x03 if fault == 'V' else 0x33, idle=3, oe=0)
                check(emit, 'ps2_frame', observed, expected, engine=index, sequence=sequence,
                      sent=value, frame=fault)
                if irq:
                    await engine.write(12, irq)
        finally:
            if not io.poisoned:
                await engine.write(0, 0x22)  # Abort and release protocol pads.


async def ps2(io, fixture, emit, trace):
    import serial

    if port_key(fixture['nano_port']) == port_key(fixture['port']):
        raise ValueError('Nano and Arty bridge must use distinct USB serial ports')
    with serial.Serial(fixture['nano_port'], 115200, timeout=.05, write_timeout=2,
                       rtscts=False, dsrdtr=False) as port:
        peer = TracedPort(port, 'ps2_nano', trace)
        await asyncio.to_thread(wait_reply, peer, 'PING', 'PIO_PS2_NANO_V1')

        async def send(sequence, value, fault):
            message = f'{sequence} {value} {fault}'
            await asyncio.to_thread(wait_reply, peer, f'SEND {message}', f'SENT {message}')

        await receive_with_sender(io, send, emit)
