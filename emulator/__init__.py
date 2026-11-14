"""
RISC-V-like assembly emulator.
Pure Python, no external dependencies.
"""

from emulator.types import wrap32, Instruction, Operand, OperandKind
from emulator.memory import Memory
from emulator.cpu import CPU
from emulator.parser import parse_program

__all__ = [
    "wrap32",
    "Instruction",
    "Operand",
    "OperandKind",
    "Memory",
    "CPU",
    "parse_program",
]
