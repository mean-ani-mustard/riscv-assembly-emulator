"""
Unittest for the emulator: ALU wrap, parser, branches, call/ret, load/store, builtins, CLI.
"""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from emulator.cli import main
from emulator.cpu import CPU, ExecutionError
from emulator.memory import Memory, MemoryAccessError
from emulator.parser import ParseError, parse_program
from emulator.types import MAX_INT32, MIN_INT32, wrap32

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def run(src: str, max_steps: int = 100_000) -> tuple[CPU, str]:
    """Run a program to completion; return the CPU and everything it printed."""
    cpu = CPU(Memory())
    cpu.load_program(*parse_program(src))
    out = io.StringIO()
    with redirect_stdout(out):
        cpu.run(max_steps=max_steps)
    return cpu, out.getvalue()


class TestWrap32(unittest.TestCase):
    """Test 32-bit signed wrap after arithmetic."""

    def test_normal_range(self):
        self.assertEqual(wrap32(0), 0)
        self.assertEqual(wrap32(100), 100)
        self.assertEqual(wrap32(-1), -1)
        self.assertEqual(wrap32(MAX_INT32), MAX_INT32)
        self.assertEqual(wrap32(MIN_INT32), MIN_INT32)

    def test_overflow_positive(self):
        self.assertEqual(wrap32(MAX_INT32 + 1), MIN_INT32)
        self.assertEqual(wrap32(0x100000000), 0)
        self.assertEqual(wrap32(0x80000000), MIN_INT32)

    def test_overflow_negative(self):
        self.assertEqual(wrap32(MIN_INT32 - 1), MAX_INT32)


class TestMemory(unittest.TestCase):
    """Test load/store word and heap alloc/free."""

    def setUp(self):
        self.mem = Memory(stack_size=4096, heap_size=4096)

    def test_store_load_word(self):
        self.mem.store_word(0x20000000, 42)
        self.assertEqual(self.mem.load_word(0x20000000), 42)
        self.mem.store_word(0x20000004, -1)
        self.assertEqual(self.mem.load_word(0x20000004), -1)

    def test_unaligned_raises(self):
        with self.assertRaises(MemoryAccessError):
            self.mem.load_word(0x20000001)
        with self.assertRaises(MemoryAccessError):
            self.mem.store_word(0x20000002, 0)

    def test_out_of_bounds_raises(self):
        with self.assertRaises(MemoryAccessError):
            self.mem.load_word(0)
        with self.assertRaises(MemoryAccessError):
            self.mem.store_word(self.mem.stack_base, 1)
        self.mem.store_word(self.mem.stack_base - 4, 1)

    def test_alloc_free(self):
        ptr = self.mem.alloc(8)
        self.assertGreaterEqual(ptr, self.mem.heap_base)
        self.mem.store_word(ptr, 123)
        self.assertEqual(self.mem.load_word(ptr), 123)
        ptr2 = self.mem.alloc(4)
        self.assertNotEqual(ptr, ptr2)
        self.mem.free(ptr)
        self.assertEqual(self.mem.alloc(8), ptr)

    def test_invalid_free_raises(self):
        ptr = self.mem.alloc(8)
        with self.assertRaises(MemoryAccessError):
            self.mem.free(ptr + 4)
        self.mem.free(ptr)
        with self.assertRaises(MemoryAccessError):
            self.mem.free(ptr)

    def test_free_blocks_are_merged(self):
        blocks = [self.mem.alloc(1024) for _ in range(4)]
        with self.assertRaises(MemoryAccessError):
            self.mem.alloc(4)
        for ptr in (blocks[1], blocks[2]):
            self.mem.free(ptr)
        self.assertEqual(self.mem.alloc(2048), blocks[1])


class TestParser(unittest.TestCase):
    """Test parsing and label resolution."""

    def test_parse_simple(self):
        src = """
        main:
            ADD a0, 0, 1
            RET
        """
        instrs, labels, data = parse_program(src)
        self.assertEqual(len(instrs), 2)
        self.assertEqual(labels, {"main": 0})
        self.assertEqual(instrs[0].opcode, "ADD")
        self.assertEqual(str(instrs[0]), "ADD a0, 0, 1")
        self.assertEqual(instrs[1].opcode, "RET")

    def test_parse_with_data(self):
        src = """
        main:
            LA a0, msg
            CALL printf
            RET
        .string msg "hi"
        .string other, "x, y"
        .word nums 1, -2 0x10
        """
        instrs, labels, data = parse_program(src)
        self.assertEqual(
            [(d.kind, d.label, d.value) for d in data],
            [("string", "msg", "hi"), ("string", "other", "x, y"), ("word", "nums", [1, -2, 16])],
        )

    def test_register_names_are_case_insensitive_and_normalized(self):
        cpu, _ = run("ADD a01, 0, 5\nADD A2, a1, 0\nSUB SP, Sp, 4")
        self.assertEqual(cpu.get_reg("a2"), 5)
        self.assertEqual(cpu.get_reg("sp") & 0xFFFFFFFF, 0x7FFFFFF8)

    def test_constant_range(self):
        cpu, _ = run("ADD a0, 0, 0xFFFFFFFF\nADD a1, 0, -2147483648\nADD a2, 0, +0x7fffffff")
        self.assertEqual(
            [cpu.get_reg(r) for r in ("a0", "a1", "a2")], [-1, MIN_INT32, MAX_INT32]
        )

    def test_labels(self):
        src = """
        start: first:
            ADD a0, a0, 1
        loop:ADD a0, a0, 1
            BLT a0, 5, loop
        end:
        """
        instrs, labels, data = parse_program(src)
        self.assertEqual(labels, {"start": 0, "first": 0, "loop": 4, "end": 12})

    def test_comments(self):
        src = """
        # full-line comment
        ADD a0, zero, 1   ; trailing comment
        ADD a1, zero, 2   # trailing comment
        """
        instrs, labels, data = parse_program(src)
        self.assertEqual(len(instrs), 2)

    def test_string_keeps_comment_chars_and_escapes(self):
        src = r'.string msg "a # b; \"q\" \\n\t\n"  # comment'
        instrs, labels, data = parse_program(src)
        self.assertEqual(data[0].value, 'a # b; "q" \\n\t\n')

    def test_errors_report_the_line(self):
        bad_programs = {
            "unknown instruction": "ADD a0, a0, 1\nFOO a0",
            "wrong operand count": "ADD a0, a0, 1\nADD a0, a0",
            "non-register destination": "ADD a0, a0, 1\nADD 5, a0, a0",
            "invalid operand": "ADD a0, a0, 1\nADD a0, a0, @x",
            "non-ASCII digit": "ADD a0, a0, 1\nADD a0, a0, \u0663",
            "digit separator": "ADD a0, a0, 1\nADD a0, a0, 1_000",
            "constant too large": "ADD a0, a0, 1\nADD a0, a0, 0x100000000",
            "constant too small": "ADD a0, a0, 1\nADD a0, a0, -2147483649",
            "invalid .word value": "ADD a0, a0, 1\n.word w abc",
            ".word value too large": "ADD a0, a0, 1\n.word w 99999999999",
            "undefined label": "ADD a0, a0, 1\nJUMP nowhere",
            "duplicate label": "x:\nx:",
            "label named like a register": "ADD a0, a0, 1\na01:",
            "label named like a built-in": "ADD a0, a0, 1\nprintf:",
            "data label named like a built-in": 'ADD a0, a0, 1\n.string strlen "x"',
            "invalid label": "ADD a0, a0, 1\n1x:",
            "non-ASCII label": "ADD a0, a0, 1\n\u10ea\u10d8\u10d9\u10da\u10d8:",
            "unterminated string": 'ADD a0, a0, 1\n.string m "abc',
            "unknown directive": "ADD a0, a0, 1\n.byte b 1",
        }
        for name, src in bad_programs.items():
            with self.subTest(name), self.assertRaisesRegex(ParseError, "^line 2: "):
                parse_program(src)


class TestALU(unittest.TestCase):
    """Test arithmetic instructions."""

    def test_arithmetic(self):
        cpu, _ = run("""
            ADD a0, 7, -0x2
            SUB a1, a0, 8
            MUL a2, a1, a0
            ADD zero, 1, 1
        """)
        self.assertEqual(cpu.get_reg("a0"), 5)
        self.assertEqual(cpu.get_reg("a1"), -3)
        self.assertEqual(cpu.get_reg("a2"), -15)
        self.assertEqual(cpu.get_reg("zero"), 0)

    def test_wraps_to_32_bits(self):
        cpu, _ = run("""
            ADD a0, 0x7FFFFFFF, 1
            MUL a1, 0x10000, 0x10000
        """)
        self.assertEqual(cpu.get_reg("a0"), MIN_INT32)
        self.assertEqual(cpu.get_reg("a1"), 0)

    def test_div_truncates_toward_zero(self):
        cpu, _ = run("""
            DIV a0, 7, 2
            DIV a1, -7, 2
            DIV a2, 7, -2
            DIV a3, -7, -2
        """)
        self.assertEqual([cpu.get_reg(f"a{i}") for i in range(4)], [3, -3, -3, 3])

    def test_div_zero(self):
        with self.assertRaisesRegex(ExecutionError, "Division by zero"):
            run("""
            main:
                ADD a0, 0, 1
                DIV a0, a0, 0
                RET
            """)


class TestBranches(unittest.TestCase):
    """Test branch and jump instructions."""

    def test_blt_loop(self):
        cpu, _ = run("""
        main:
            ADD a0, 0, 0
            ADD a1, 0, 3
        loop:
            ADD a0, a0, 1
            BLT a0, a1, loop
        """)
        self.assertEqual(cpu.get_reg("a0"), 3)

    def test_beq_bne(self):
        cpu, _ = run("""
        main:
            ADD a0, 0, 7
            ADD a1, 0, 7
            BNE a0, a1, skip
            ADD a0, 0, 1
        skip:
            BEQ a0, 1, end
            ADD a0, 0, 99
        end:
        """)
        self.assertEqual(cpu.get_reg("a0"), 1)

    def test_every_condition(self):
        # opcode: (operands that take the branch, operands that fall through)
        cases = {
            "BLT": ("1, 2", "2, 2"),
            "BLE": ("2, 2", "3, 2"),
            "BEQ": ("2, 2", "1, 2"),
            "BNE": ("1, 2", "2, 2"),
            "BGT": ("2, 1", "2, 2"),
            "BGE": ("2, 2", "1, 2"),
        }
        for opcode, (taken, not_taken) in cases.items():
            with self.subTest(opcode):
                cpu, _ = run(f"{opcode} {taken}, end\nADD a0, 0, 1\nend:")
                self.assertEqual(cpu.get_reg("a0"), 0)
                cpu, _ = run(f"{opcode} {not_taken}, end\nADD a0, 0, 1\nend:")
                self.assertEqual(cpu.get_reg("a0"), 1)

    def test_numeric_and_register_targets(self):
        cpu, _ = run("""
            BEQ zero, zero, 8
            ADD a0, 0, 1
            ADD a1, 0, 20
            JUMP a1
            ADD a0, 0, 2
        """)
        self.assertEqual(cpu.get_reg("a0"), 0)

    def test_jump_outside_program_raises(self):
        for target in ("0x999", "2", "-4"):
            with self.subTest(target), self.assertRaisesRegex(ExecutionError, "Invalid PC"):
                run(f"JUMP {target}\nADD a0, 0, 1")


class TestCallRet(unittest.TestCase):
    """Test CALL and RET with stack."""

    def test_call_ret(self):
        cpu, _ = run("""
        main:
            ADD a0, 0, 0
            CALL foo
            JUMP end
        foo:
            ADD a0, 0, 42
            RET
        end:
        """)
        self.assertEqual(cpu.get_reg("a0"), 42)

    def test_nested_call(self):
        cpu, _ = run("""
        main:
            CALL a
            JUMP end
        a:
            CALL b
            RET
        b:
            ADD a0, 0, 11
            RET
        end:
        """)
        self.assertEqual(cpu.get_reg("a0"), 11)

    def test_starts_at_main_and_ret_from_main_halts(self):
        cpu, _ = run("""
        helper:
            ADD a0, a0, 1
            RET
        main:
            CALL helper
            RET
            ADD a0, 0, 99
        """)
        self.assertEqual(cpu.get_reg("a0"), 1)

    def test_call_through_register(self):
        cpu, out = run("""
            LA a2, foo
            CALL a2
            LA a2, printf
            LA a0, msg
            CALL a2
            JUMP end
        foo:
            ADD a1, 0, 42
            RET
        end:
        .string msg "%d"
        """)
        self.assertEqual(out, "42")

    def test_stack_overflow(self):
        with self.assertRaisesRegex(ExecutionError, "Stack overflow"):
            run("main:\nCALL main")

    def test_stack_underflow(self):
        with self.assertRaisesRegex(ExecutionError, "Stack underflow"):
            run("ADD sp, sp, 4\nRET")


class TestStepLimit(unittest.TestCase):
    """Test the max_steps limit of CPU.run."""

    def test_infinite_loop_is_stopped(self):
        with self.assertRaisesRegex(ExecutionError, "^Stopped after 50 steps without halting$"):
            run("loop:\nJUMP loop", max_steps=50)

    def test_program_may_use_exactly_the_limit(self):
        src = "ADD a0, 0, 1\nADD a0, a0, 1\nADD a0, a0, 1"
        cpu, _ = run(src, max_steps=3)
        self.assertEqual(cpu.get_reg("a0"), 3)
        with self.assertRaises(ExecutionError):
            run(src, max_steps=2)


class TestLoadStore(unittest.TestCase):
    """Test LOAD, STORE and the data section."""

    def test_load_store(self):
        cpu, _ = run("""
        main:
            ADD a1, 0, 0x20000000
            ADD a2, 0, 99
            STORE a1, a2
            LOAD a0, a1
        """)
        self.assertEqual(cpu.get_reg("a0"), 99)

    def test_stack_push_pop(self):
        cpu, _ = run("""
            SUB sp, sp, 4
            STORE sp, -5
            LOAD a0, sp
            ADD sp, sp, 4
        """)
        self.assertEqual(cpu.get_reg("a0"), -5)

    def test_word_data_after_odd_length_string(self):
        cpu, _ = run("""
            LOAD a0, nums
            LA a1, nums
            ADD a1, a1, 4
            LOAD a1, a1
        .string s "ab"
        .word nums 7 -8
        """)
        self.assertEqual((cpu.get_reg("a0"), cpu.get_reg("a1")), (7, -8))

    def test_invalid_address_raises(self):
        for address in ("0", "0xFFFFFFFC"):
            with self.subTest(address), self.assertRaisesRegex(MemoryAccessError, "Invalid read at 0x"):
                run(f"LOAD a0, {address}")
        with self.assertRaisesRegex(MemoryAccessError, "Invalid write at 0xfffffffc"):
            run("SUB a1, zero, 4\nSTORE a1, 1")


class TestBuiltins(unittest.TestCase):
    """Test printf, strlen, malloc, free and realloc."""

    def test_strlen(self):
        cpu, _ = run('LA a0, s\nCALL strlen\n.string s "abc"')
        self.assertEqual(cpu.get_reg("a0"), 3)

    def test_printf_plain(self):
        cpu, out = run('LA a0, s\nCALL printf\n.string s "Hi\\n"')
        self.assertEqual(out, "Hi\n")
        self.assertEqual(cpu.get_reg("a0"), 3)

    def test_printf_format(self):
        cpu, out = run("""
            ADD a1, 0, -7
            ADD a2, 0, 255
            ADD a3, 0, 65
            LA a4, name
            LA a0, fmt
            CALL printf
        .string name "asm"
        .string fmt "%d %x %c %s 100%% %q"
        """)
        self.assertEqual(out, "-7 ff A asm 100% %q")
        self.assertEqual(cpu.get_reg("a0"), len(out))

    def test_printf_utf8(self):
        cpu, out = run('LA a0, s\nCALL printf\n.string s "გამარჯობა"')
        self.assertEqual(out, "გამარჯობა")
        self.assertEqual(cpu.get_reg("a0"), len("გამარჯობა".encode("utf-8")))

    def test_malloc_free_reuses_block(self):
        cpu, _ = run("""
            ADD a0, 0, 16
            CALL malloc
            ADD a1, a0, 0
            CALL free
            ADD a0, 0, 8
            CALL malloc
        """)
        self.assertNotEqual(cpu.get_reg("a0"), 0)
        self.assertEqual(cpu.get_reg("a0"), cpu.get_reg("a1"))

    def test_malloc_failure_returns_zero(self):
        for size in ("0", "-4", "0x100000"):
            with self.subTest(size):
                cpu, _ = run(f"ADD a0, 0, {size}\nCALL malloc")
                self.assertEqual(cpu.get_reg("a0"), 0)

    def test_free_null_is_ignored(self):
        run("ADD a0, 0, 0\nCALL free")

    def test_double_free_raises(self):
        with self.assertRaises(MemoryAccessError):
            run("""
                ADD a0, 0, 8
                CALL malloc
                ADD a2, a0, 0
                CALL free
                ADD a0, a2, 0
                CALL free
            """)

    def test_realloc_keeps_contents(self):
        cpu, _ = run("""
            ADD a0, 0, 4
            CALL malloc
            STORE a0, 1234
            ADD a1, 0, 64
            CALL realloc
            LOAD a2, a0
        """)
        self.assertNotEqual(cpu.get_reg("a0"), 0)
        self.assertEqual(cpu.get_reg("a2"), 1234)

    def test_realloc_null_allocates_and_zero_size_frees(self):
        cpu, _ = run("""
            ADD a0, 0, 0
            ADD a1, 0, 8
            CALL realloc
            ADD a2, a0, 0
            ADD a1, 0, 0
            CALL realloc
        """)
        self.assertNotEqual(cpu.get_reg("a2"), 0)
        self.assertEqual(cpu.get_reg("a0"), 0)


class TestExamples(unittest.TestCase):
    """Run the example programs end-to-end and check what they print."""

    EXPECTED = {
        "call_register.asm": "foo returned 42\n",
        "div_truncation.asm": "-3 / 2 = -1\n",
        "fact_iter_stack.asm": "6! = 720\n",
        "gcd.asm": "gcd(1071, 462) = 21\n",
        "heap_array.asm": "".join(f"array[{i}] = {i * i}\n" for i in range(5)),
        "hello.asm": "Hello, world!\n",
        "hello_strlen.asm": "Hello from emulator!\nstrlen = 21\n",
        "sum_1_to_n.asm": "1 + 2 + ... + 10 = 55\n",
        "sum_loop.asm": "counted to 10\n",
    }

    def test_examples(self):
        for name, expected in self.EXPECTED.items():
            with self.subTest(name):
                _, out = run((EXAMPLES / name).read_text(encoding="utf-8"))
                self.assertEqual(out, expected)

    def test_every_example_is_covered(self):
        on_disk = {path.name for path in EXAMPLES.glob("*.asm")}
        self.assertEqual(on_disk, set(self.EXPECTED) | {"invalid_mem_access.asm"})


class TestCLI(unittest.TestCase):
    """Test the command-line entry point."""

    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_runs_program(self):
        code, out, err = self.run_cli(str(EXAMPLES / "hello.asm"))
        self.assertEqual((code, out, err), (0, "Hello, world!\n", ""))

    def test_trace_shows_each_instruction_and_its_result(self):
        code, out, _ = self.run_cli(str(EXAMPLES / "sum_loop.asm"), "--trace")
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "PC=0x0  ADD a1, 0, 0  [a1=0]  sp=0x7ffffffc")
        self.assertIn("PC=0xc  BLT a1, a2, loop  [a1=10 a2=10]  sp=0x7ffffffc", lines)

    def test_runtime_error_exit_code(self):
        code, _, err = self.run_cli(str(EXAMPLES / "invalid_mem_access.asm"))
        self.assertEqual(code, 1)
        self.assertEqual(err, "Memory error at PC=0x0: Invalid read at 0x0\n")

    def test_reads_utf8_file_with_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom.asm"
            path.write_text('main:\nLA a0, s\nCALL printf\n.string s "ok"', encoding="utf-8-sig")
            self.assertEqual(self.run_cli(str(path)), (0, "ok", ""))

    def test_max_steps_stops_infinite_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "loop.asm"
            path.write_text("loop:\n    JUMP loop\n", encoding="utf-8")
            code, _, err = self.run_cli(str(path), "--max-steps", "100")
        self.assertEqual(code, 1)
        self.assertEqual(err, "Execution error at PC=0x0: Stopped after 100 steps without halting\n")

    def test_max_steps_must_be_a_positive_integer(self):
        for value in ("0", "-5", "ten"):
            with self.subTest(value):
                err = io.StringIO()
                with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
                    main([str(EXAMPLES / "hello.asm"), "--max-steps", value])
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("must be a positive integer", err.getvalue())

    def test_missing_file(self):
        code, _, err = self.run_cli(str(EXAMPLES / "does_not_exist.asm"))
        self.assertEqual(code, 1)
        self.assertIn("Error reading", err)


if __name__ == "__main__":
    unittest.main()
