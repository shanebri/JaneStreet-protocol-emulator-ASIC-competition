"""Run the actual bench scenario through UART and the modeled Arty jumpers."""
import os
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Timer

from test_bringup_serial import WireTransport
from bringup.capture import save_json
from bringup.engine_link_demo import run


@cocotb.test()
async def engine_link_demo(dut):
    dut.reset.value = 1
    dut.uart_rx.value = 1
    cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start())
    await Timer(400, unit='ns')
    dut.reset.value = 0
    await Timer(800, unit='ns')
    out = Path(os.environ['BRINGUP_SIM_OUT'])
    result = await run(WireTransport(dut), lambda: Timer(200, unit='us'), out)
    save_json(out / 'result.json', dict(status='PASS', evidence_kind='simulation', **result))
