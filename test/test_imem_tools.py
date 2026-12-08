"""Python unit tests for the assembler and 64-word reference model."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from pioasm import assemble
from pio_reference import Chip, Engine, START


class AssemblerTests(unittest.TestCase):
    def test_program_and_origin_limits(self):
        self.assertEqual(len(assemble("nop\n" * 64, imem64=True)), 64)
        self.assertEqual(assemble("last: jmp last", imem64=True, origin=63), [31])
        for source, options in (("nop\n" * 33, {}), ("nop", {"origin": 32}),
                                ("nop", {"imem64": True, "origin": 64}),
                                ("nop\nhalt", {"imem64": True, "origin": 63})):
            with self.subTest(options=options), self.assertRaises(ValueError):
                assemble(source, **options)

    def test_label_paging_and_numeric_offsets(self):
        self.assertEqual(assemble("start: jmp !x, start\njmp 7", imem64=True, origin=40), [0x28, 7])
        for source in ("jmp upper\nupper: halt", "lower: nop\njmp lower"):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "crosses a 32-word page"):
                assemble(source, imem64=True, origin=31)

    def test_cli_outputs_contiguous_words_at_origin(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "sample.asm"
            source.write_text("loop: jmp loop\nhalt\n")
            subprocess.run([sys.executable, str(ROOT / "tools" / "pioasm.py"), str(source),
                            "--imem64", "--origin", "0x20"], check=True, capture_output=True)
            self.assertEqual(source.with_suffix(".hex").read_text(), "0000\nC080\n")


class ReferenceTests(unittest.TestCase):
    def test_width_and_execctrl_masks(self):
        for width, mask in ((5, 0xffff), (6, 0x7ffff)):
            with self.subTest(width=width):
                engine = Engine(imem_addr_w=width)
                self.assertEqual(len(engine.imem), 1 << width)
                self.assertEqual(engine.read_word(0x11), 0x03e0)
                engine.step(word_write=(0x11, 0xffffffff))
                self.assertEqual(engine.read_word(0x11), mask)
                engine.step(control=START)
                self.assertEqual(engine.pc, (1 << width) - 1)
        with self.assertRaises(ValueError):
            Engine(imem_addr_w=7)

    def test_crossing_wrap_and_injected_jump(self):
        engine = Engine(imem_addr_w=6)
        engine.imem[30:33] = assemble("pull block\nmov exec, osr\nhalt")
        engine.imem[35:37] = assemble("set x, 7\nnop")
        # ENTRY=30, wrap bottom=35, wrap top=36.
        engine.step(word_write=(0x11, 0x30000 | (30 << 10) | (4 << 5) | 3))
        engine.step(word_write=(8, 3))  # Inject JMP 3 after crossing to page 1.
        engine.step(control=START)
        pcs = [engine.pc]
        for _ in range(5):
            engine.step()
            pcs.append(engine.pc)
        self.assertEqual(pcs, [30, 31, 32, 35, 36, 35])
        self.assertEqual(engine.x, 7)

    def test_out_and_mov_pc_use_imem_width(self):
        for jump in ("out pc, 6", "mov pc, osr"):
            with self.subTest(jump=jump):
                for width, target in ((5, 10), (6, 42)):
                    engine = Engine(imem_addr_w=width)
                    engine.imem[:2] = assemble(f"pull block\n{jump}")
                    engine.step(word_write=(8, 0x100 | 42))
                    engine.step(control=START)
                    engine.step()
                    engine.step()
                    self.assertEqual(engine.pc, target)

    def test_banked_chip_addressing_version_and_reset(self):
        def write(address, value):
            for shift in (0, 4):
                chip.step(address | 0x10, (value >> shift) & 15)
                chip.step(address)

        def read(address):
            result = 0
            for shift in (0, 4):
                pins = chip.step(address | 0x20)
                result |= (pins.uio_out & 15) << shift
                chip.step(address)
            return result

        chip = Chip(imem_addr_w=6)
        chip.step(0)
        self.assertEqual(read(15), 0x22)
        write(15, 1)
        write(2, 0xff)
        self.assertEqual(read(2), 63)
        write(3, 0x34)
        write(4, 0x12)
        self.assertEqual(read(2), 0)
        self.assertEqual(chip.engines[1].imem[63], 0x1234)
        self.assertIsNone(chip.engines[0].imem[63])
        chip.step(rst_n=False)
        chip.step(0)
        self.assertEqual(read(15), 0x22)
        self.assertEqual(chip.selected, 0)
        self.assertEqual(chip.engines[1].imem[63], 0x1234)


if __name__ == "__main__":
    unittest.main()
