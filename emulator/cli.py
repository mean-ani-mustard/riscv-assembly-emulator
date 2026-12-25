"""
CLI: run assembly from the terminal.
  python -m emulator.cli program.asm [--trace] [--max-steps N]
"""

import argparse
import sys

from emulator.cpu import CPU, ExecutionError
from emulator.memory import Memory, MemoryAccessError
from emulator.parser import ParseError, parse_program


def _positive_int(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        value = 0
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be a positive integer, got {text!r}")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run RISC-V-like assembly")
    parser.add_argument("program", help="Path to .asm file")
    parser.add_argument(
        "--trace",
        action="store_true",
        help="After each step print its PC, the instruction and the registers",
    )
    parser.add_argument(
        "--max-steps",
        type=_positive_int,
        default=1_000_000,
        metavar="N",
        help="Stop with an error if the program runs more than N steps (default: 1000000)",
    )
    args = parser.parse_args(argv)

    try:
        with open(args.program, encoding="utf-8-sig") as f:
            source = f.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"Error reading {args.program}: {e}", file=sys.stderr)
        return 1

    try:
        instructions, code_labels, data_directives = parse_program(source)
    except ParseError as e:
        print(f"Parse error: {e}", file=sys.stderr)
        return 1

    if not instructions:
        print("No instructions.", file=sys.stderr)
        return 1

    cpu = CPU(Memory())
    try:
        cpu.load_program(instructions, code_labels, data_directives)
    except MemoryAccessError as e:
        print(f"Load error: {e}", file=sys.stderr)
        return 1

    try:
        cpu.run(trace=args.trace, max_steps=args.max_steps)
    except ExecutionError as e:
        print(f"Execution error at PC=0x{cpu.pc:x}: {e}", file=sys.stderr)
        return 1
    except MemoryAccessError as e:
        print(f"Memory error at PC=0x{cpu.pc:x}: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
