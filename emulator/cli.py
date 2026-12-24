"""
CLI: run assembly from the terminal.
  python -m emulator.cli program.asm [--trace]
"""

import argparse
import sys

from emulator.cpu import CPU, ExecutionError
from emulator.memory import Memory, MemoryAccessError
from emulator.parser import ParseError, parse_program


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run RISC-V-like assembly")
    parser.add_argument("program", help="Path to .asm file")
    parser.add_argument(
        "--trace",
        action="store_true",
        help="After each step print its PC, the instruction and the registers",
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
        cpu.run(trace=args.trace)
    except ExecutionError as e:
        print(f"Execution error at PC=0x{cpu.pc:x}: {e}", file=sys.stderr)
        return 1
    except MemoryAccessError as e:
        print(f"Memory error at PC=0x{cpu.pc:x}: {e}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
