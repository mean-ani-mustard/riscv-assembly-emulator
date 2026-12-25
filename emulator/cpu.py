"""CPU: registers, program counter and the fetch-execute loop."""

import operator

from emulator.builtins import BUILTINS
from emulator.memory import Memory
from emulator.types import DataDirective, Instruction, Operand, OperandKind, wrap32


class ExecutionError(Exception):
    """Runtime error during execution."""


def _div(x: int, y: int) -> int:
    """Integer division rounding toward zero."""
    if y == 0:
        raise ExecutionError("Division by zero")
    quotient = abs(x) // abs(y)
    return quotient if (x < 0) == (y < 0) else -quotient


_ALU = {"ADD": operator.add, "SUB": operator.sub, "MUL": operator.mul, "DIV": _div}
_BRANCH = {
    "BLT": operator.lt, "BLE": operator.le, "BEQ": operator.eq,
    "BNE": operator.ne, "BGT": operator.gt, "BGE": operator.ge,
}

# Built-ins get addresses outside every memory region, so they can be called through a pointer.
_BUILTIN_ADDRS = {name: 0x30000000 + 4 * i for i, name in enumerate(BUILTINS)}
_BUILTIN_AT = {addr: BUILTINS[name] for name, addr in _BUILTIN_ADDRS.items()}


class CPU:
    """Executes a parsed program against a Memory."""

    def __init__(self, memory: Memory):
        self.memory = memory
        self.pc = 0
        self._regs: dict[str, int] = {}
        self._instructions: list[Instruction] = []
        self._labels: dict[str, int] = {}

    def get_reg(self, name: str) -> int:
        return self._regs.get(name, 0)

    def set_reg(self, name: str, value: int) -> None:
        if name != "zero":
            self._regs[name] = wrap32(value)

    def load_program(
        self,
        instructions: list[Instruction],
        code_labels: dict[str, int],
        data_directives: list[DataDirective],
    ) -> None:
        """Load code and data; execution starts at main, or at the first instruction."""
        self._instructions = instructions
        self._labels = _BUILTIN_ADDRS | code_labels

        addr = self.memory.data_base
        for directive in data_directives:
            if directive.kind == "string":
                data = directive.value.encode("utf-8") + b"\0"
            else:
                addr = (addr + 3) & ~3  # words must be aligned
                data = b"".join((v & 0xFFFFFFFF).to_bytes(4, "little") for v in directive.value)
            self._labels[directive.label] = addr
            for byte in data:
                self.memory.store_byte(addr, byte)
                addr += 1

        self.set_reg("sp", self.memory.stack_base)
        self._push(len(instructions) * 4)  # a RET from main lands past the end and halts
        self.pc = code_labels.get("main", 0)

    def _value(self, operand: Operand) -> int:
        """Signed 32-bit value of a register, a constant or a label's address."""
        if operand.kind is OperandKind.REG:
            return self.get_reg(operand.value)
        if operand.kind is OperandKind.IMM:
            return wrap32(operand.value)
        return self._labels[operand.value]

    def _address(self, operand: Operand) -> int:
        """Operand value as an unsigned 32-bit address."""
        return self._value(operand) & 0xFFFFFFFF

    def _push(self, value: int) -> None:
        sp = (self.get_reg("sp") & 0xFFFFFFFF) - 4
        if sp < self.memory.stack_limit:
            raise ExecutionError("Stack overflow")
        self.memory.store_word(sp, value)
        self.set_reg("sp", sp)

    def _pop(self) -> int:
        sp = self.get_reg("sp") & 0xFFFFFFFF
        if sp >= self.memory.stack_base:
            raise ExecutionError("Stack underflow")
        value = self.memory.load_word(sp)
        self.set_reg("sp", sp + 4)
        return value

    def halted(self) -> bool:
        """True once PC is just past the last instruction."""
        return self.pc == len(self._instructions) * 4

    def step(self, trace: bool = False) -> bool:
        """Execute one instruction; return False if the program has halted."""
        if self.halted():
            return False
        pc = self.pc
        if pc % 4 != 0 or not 0 <= pc < len(self._instructions) * 4:
            raise ExecutionError(f"Invalid PC: 0x{pc:x}")

        instr = self._instructions[pc // 4]
        opcode, ops = instr.opcode, instr.operands
        next_pc = pc + 4

        if opcode in _ALU:
            self.set_reg(ops[0].value, _ALU[opcode](self._value(ops[1]), self._value(ops[2])))
        elif opcode in _BRANCH:
            if _BRANCH[opcode](self._value(ops[0]), self._value(ops[1])):
                next_pc = self._address(ops[2])
        elif opcode == "JUMP":
            next_pc = self._address(ops[0])
        elif opcode == "CALL":
            target = self._address(ops[0])
            if target in _BUILTIN_AT:
                _BUILTIN_AT[target](self, self.memory)
            else:
                self._push(next_pc)
                next_pc = target
        elif opcode == "RET":
            next_pc = self._pop() & 0xFFFFFFFF
        elif opcode == "LA":
            self.set_reg(ops[0].value, self._value(ops[1]))
        elif opcode == "LOAD":
            self.set_reg(ops[0].value, self.memory.load_word(self._address(ops[1])))
        else:  # STORE
            self.memory.store_word(self._address(ops[0]), self._value(ops[1]))

        self.pc = next_pc
        if trace:
            names = sorted(self._regs.keys() - {"sp"}, key=lambda name: (len(name), name))
            regs = " ".join(f"{name}={self._regs[name]}" for name in names)
            sp = self.get_reg("sp") & 0xFFFFFFFF
            print(f"PC=0x{pc:x}  {instr}  [{regs}]  sp=0x{sp:x}")
        return True

    def run(self, trace: bool = False, max_steps: int | None = None) -> None:
        """Run until the program halts; raise ExecutionError if it needs more than max_steps."""
        steps = 0
        while self.step(trace):
            steps += 1
            if steps == max_steps and not self.halted():
                raise ExecutionError(f"Stopped after {max_steps} steps without halting")
