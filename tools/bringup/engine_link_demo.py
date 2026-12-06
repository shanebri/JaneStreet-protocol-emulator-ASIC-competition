"""Run the Arty engine-link demo and save input and output pin captures."""
import argparse
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bringup.capture import export_samples, save_json
from bringup.scenarios import equal, load
from bringup.transport import SerialTransport
from pio_host import GPIO_OWNER, GROUP_CONTROL, GROUP_START_BOTH, PIOHost

CLOCK_HZ = 50_000_000
CAPTURE_SAMPLES = 1024
INPUT_CLOCK = 1      # JA2, dedicated output 1
OUTPUT_CLOCK = 4     # JB2, dedicated output 4
INPUT_DATA = 12      # JA4, dedicated input 0
OUTPUT_DATA = 13     # JA7, dedicated input 1
HOST_STROBES = 3 << 20
LINK_MODE, LINK_PRESENT = 0x1F, 1 << 31
CTRL, STATUS, LEVEL, DEBUG = 0, 1, 11, 13
EXPECTED = list(range(0xF4, 0x100))

PRODUCER = """
.sideset
    set x, 11 side 0
frame:
    mov osr, ~x
    set y, 7
bit:
    out pins, 1 side 0 [4]
    in pins, 1 side 1 [1]
    jmp y--, bit side 1
    nop side 0
    in null, 24
    push block
    jmp x--, frame
    halt
"""

CONSUMER = """
.sideset
    set x, 11 side 0
frame:
    pull block side 0
    set y, 7
bit:
    out pins, 1 side 0 [4]
    nop side 1 [1]
    jmp y--, bit side 1
    nop side 0
    jmp x--, frame
    halt
"""


def decode(samples, clock, data):
    bits = []
    previous = 0
    for sample in samples:
        level = (sample >> clock) & 1
        if level and not previous:
            bits.append((sample >> data) & 1)
        previous = level
    if len(bits) % 8:
        raise ValueError(f'incomplete serial frame on trace clock {clock}: {len(bits)} bits')
    return [sum(bit << pos for pos, bit in enumerate(bits[i:i + 8]))
            for i in range(0, len(bits), 8)]


def check_frames(actual, expected, context):
    if actual != expected:
        raise AssertionError(f'{context}: expected {expected}, got {actual}')


async def capture(io, wait_for_trace, folder, *, trigger, start):
    await io.trace_arm(trigger, falling=False)
    await start()
    await wait_for_trace()
    status = await io.trace_status()
    if not (status['triggered'] and status['done'] and status['count'] >= CAPTURE_SAMPLES):
        raise ValueError(f'incomplete capture in {folder.name}: {status}')
    words = [await io.trace_read(i) for i in range(CAPTURE_SAMPLES)]
    folder.mkdir()
    export_samples(folder, words, CLOCK_HZ, decimation=0)
    ingress = decode(words, INPUT_CLOCK, INPUT_DATA)
    egress = decode(words, OUTPUT_CLOCK, OUTPUT_DATA)
    host_strobes = sum(bool(word & HOST_STROBES) for word in words)
    result = dict(ingress=ingress, egress=egress, host_strobe_samples=host_strobes)
    save_json(folder / 'decoded.json', result)
    equal(host_strobes, 0, f'{folder.name} host strobe samples')
    return result


async def configure(io, source, sink):
    await io.reset()
    equal(await source.read(15), 0x21, 'PIO revision')
    equal(await source.read_word(LINK_MODE), LINK_PRESENT, 'link capability and reset mode')
    await source.write_word(GPIO_OWNER, (1 << 3) | (1 << 4))
    for engine, program, width_base, side_pin in (
        (source, PRODUCER, 1 << 3, 1),
        (sink, CONSUMER, (1 << 3) | 3, 4),
    ):
        await load(engine, program)
        await engine.write_word(0x10, 3)  # Shift IN and OUT to the right.
        await engine.write_word(0x11, 0x83E0)  # Optional legacy one-bit side-set.
        await engine.write_word(0x12, width_base | (side_pin << 17))
        await engine.write_word(0x13, 1)
    await source.write_word(LINK_MODE, 1)
    equal(await sink.read_word(LINK_MODE), LINK_PRESENT | 1, 'link enabled')


async def check_drained(source, sink):
    for i, engine in enumerate((source, sink)):
        equal((await engine.read(STATUS)) & 5, 0, f'engine {i} halted without fault')
        equal(await engine.read(LEVEL), 0, f'engine {i} FIFO levels')
        equal(await engine.read(DEBUG), 0, f'engine {i} debug flags')


async def run(io, wait_for_trace, out):
    await io.require_v2()
    host = PIOHost(io)
    source, sink = host.engine(0), host.engine(1)
    await configure(io, source, sink)
    together = await capture(
        io, wait_for_trace, out / 'forwarding', trigger=INPUT_CLOCK,
        start=lambda: source.write_word(GROUP_CONTROL, GROUP_START_BOTH),
    )
    check_frames(together['ingress'], EXPECTED, 'forwarding ingress')
    check_frames(together['egress'], EXPECTED, 'forwarding egress')
    await check_drained(source, sink)

    await configure(io, source, sink)
    fill = await capture(
        io, wait_for_trace, out / 'backpressure-fill', trigger=INPUT_CLOCK,
        start=lambda: source.write(CTRL, 1),
    )
    check_frames(fill['ingress'], EXPECTED[:9], 'backpressure ingress before stall')
    check_frames(fill['egress'], [], 'stopped consumer')
    levels = [await source.read(LEVEL), await sink.read(LEVEL)]
    equal(levels[0], 0x40, 'engine 0 RX full')
    equal(levels[1], 0x04, 'engine 1 TX full')
    equal((await source.read(STATUS)) & 3, 3, 'producer blocked')
    drain = await capture(
        io, wait_for_trace, out / 'backpressure-drain', trigger=OUTPUT_CLOCK,
        start=lambda: sink.write(CTRL, 1),
    )
    check_frames(drain['ingress'], EXPECTED[9:], 'producer resumes after backpressure')
    check_frames(drain['egress'], EXPECTED, 'ordered backpressure recovery')
    await check_drained(source, sink)
    await io.reset()
    equal(await source.read_word(LINK_MODE), LINK_PRESENT, 'reset disables link')
    return dict(frames_forwarded=len(EXPECTED), rx0_full=levels[0] >> 4,
                tx1_full=levels[1], reset_disables_link=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    import serial

    args.out.mkdir(parents=True, exist_ok=False)
    try:
        with serial.Serial(args.port, 115200, timeout=0.05, write_timeout=2) as port:
            result = asyncio.run(run(SerialTransport(port), lambda: asyncio.sleep(0.005), args.out))
    except (OSError, ValueError, AssertionError) as exc:
        save_json(args.out / 'result.json', dict(status='FAIL', error=str(exc), evidence_kind='hardware_transport'))
        parser.exit(1, f'FAIL: {exc}\n')
    save_json(args.out / 'result.json', dict(status='PASS', evidence_kind='hardware_transport', **result))
    print(f'PASS: {result["frames_forwarded"]} frames, ordered backpressure recovery, reset disables link')


if __name__ == '__main__':
    main()
