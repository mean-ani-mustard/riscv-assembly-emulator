"""Shared types: 32-bit wrapping, operands, instructions and data directives."""

from dataclasses import dataclass
from enum import Enum

MIN_INT32 = -(2 ** 31)
MAX_INT32 = (2 ** 31) - 1


def wrap32(value: int) -> int:
    """Wrap an integer into the signed 32-bit range."""
    value &= 0xFFFFFFFF
    if value > MAX_INT32:
        value -= 0x100000000
    return value


class OperandKind(Enum):
    REG = "reg"
    IMM = "imm"
    LABEL = "label"


@dataclass(frozen=True)
class Operand:
    """A register name, an integer constant or a label name."""
    kind: OperandKind
    value: str | int

    @classmethod
    def reg(cls, name: str) -> "Operand":
        return cls(OperandKind.REG, name)

    @classmethod
    def imm(cls, value: int) -> "Operand":
        return cls(OperandKind.IMM, value)

    @classmethod
    def label(cls, name: str) -> "Operand":
        return cls(OperandKind.LABEL, name)

    def is_reg(self) -> bool:
        return self.kind is OperandKind.REG

    def __str__(self) -> str:
        return str(self.value)


# Operands of each mnemonic: "r" = register only, "v" = register, constant or label.
OPERAND_SPECS = {
    "ADD": "rvv", "SUB": "rvv", "MUL": "rvv", "DIV": "rvv",
    "BLT": "vvv", "BLE": "vvv", "BEQ": "vvv", "BNE": "vvv", "BGT": "vvv", "BGE": "vvv",
    "JUMP": "v", "CALL": "v", "RET": "",
    "LA": "rv", "LOAD": "rv", "STORE": "vv",
}


@dataclass(frozen=True)
class Instruction:
    """One instruction; raises ValueError for an unknown mnemonic or wrong operands."""
    opcode: str
    operands: tuple[Operand, ...] = ()
    line: int = 0

    def __post_init__(self):
        spec = OPERAND_SPECS.get(self.opcode)
        if spec is None:
            raise ValueError(f"Unknown instruction: {self.opcode}")
        if len(self.operands) != len(spec):
            raise ValueError(
                f"{self.opcode} needs {len(spec)} operand(s), got {len(self.operands)}"
            )
        for position, (kind, operand) in enumerate(zip(spec, self.operands), 1):
            if kind == "r" and not operand.is_reg():
                raise ValueError(f"{self.opcode} operand {position} must be a register")

    def __str__(self) -> str:
        return f"{self.opcode} {', '.join(map(str, self.operands))}".rstrip()


@dataclass
class DataDirective:
    """A .string (value is the text) or .word (value is a list of ints) definition."""
    kind: str
    label: str
    value: str | list[int]
