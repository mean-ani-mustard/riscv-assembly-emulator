"""
Built-in library functions, reachable with CALL.

Arguments are passed in a0, a1, a2, ... and the result comes back in a0.
No other register is modified.
"""

import re
import sys
from itertools import count
from typing import TYPE_CHECKING, Callable

from emulator.memory import MemoryAccessError

if TYPE_CHECKING:
    from emulator.cpu import CPU
    from emulator.memory import Memory


def _pointer(cpu: "CPU", reg: str) -> int:
    return cpu.get_reg(reg) & 0xFFFFFFFF


def _read_string(memory: "Memory", ptr: int) -> bytes:
    """Read the NUL-terminated string at ptr."""
    data = bytearray()
    while (byte := memory.load_byte(ptr + len(data))) != 0:
        data.append(byte)
    return bytes(data)


def builtin_printf(cpu: "CPU", memory: "Memory") -> None:
    """
    Input: a0 = format string; a1, a2, ... = values for %d %x %c %s (%% prints %).
    Output: a0 = number of bytes printed.
    """
    args = (cpu.get_reg(f"a{i}") for i in count(1))

    def expand(match: re.Match) -> str:
        spec = match.group(1)
        if spec == "%":
            return "%"
        if spec == "d":
            return str(next(args))
        if spec == "x":
            return f"{next(args) & 0xFFFFFFFF:x}"
        if spec == "c":
            return chr(next(args) & 0xFF)
        if spec == "s":
            return _read_string(memory, next(args) & 0xFFFFFFFF).decode("utf-8", "replace")
        return match.group(0)

    fmt = _read_string(memory, _pointer(cpu, "a0")).decode("utf-8", "replace")
    text = re.sub(r"%(.)", expand, fmt, flags=re.DOTALL)
    sys.stdout.write(text)
    sys.stdout.flush()
    cpu.set_reg("a0", len(text.encode("utf-8")))


def builtin_strlen(cpu: "CPU", memory: "Memory") -> None:
    """Input: a0 = string. Output: a0 = length in bytes."""
    cpu.set_reg("a0", len(_read_string(memory, _pointer(cpu, "a0"))))


def builtin_malloc(cpu: "CPU", memory: "Memory") -> None:
    """Input: a0 = size in bytes. Output: a0 = pointer to the block (or 0 on failure)."""
    try:
        cpu.set_reg("a0", memory.alloc(cpu.get_reg("a0")))
    except MemoryAccessError:
        cpu.set_reg("a0", 0)


def builtin_free(cpu: "CPU", memory: "Memory") -> None:
    """Input: a0 = pointer from malloc/realloc (0 is ignored)."""
    ptr = _pointer(cpu, "a0")
    if ptr != 0:
        memory.free(ptr)


def builtin_realloc(cpu: "CPU", memory: "Memory") -> None:
    """
    Input: a0 = pointer (0 behaves like malloc), a1 = new size (0 behaves like free).
    Output: a0 = pointer to the resized block (or 0 on failure, leaving the old block intact).
    """
    ptr = _pointer(cpu, "a0")
    new_size = cpu.get_reg("a1")
    if ptr == 0:
        cpu.set_reg("a0", new_size)
        builtin_malloc(cpu, memory)
        return
    if new_size <= 0:
        memory.free(ptr)
        cpu.set_reg("a0", 0)
        return
    old_size = memory.allocated_size(ptr)
    try:
        new_ptr = memory.alloc(new_size)
    except MemoryAccessError:
        cpu.set_reg("a0", 0)
        return
    for i in range(min(old_size, new_size)):
        memory.store_byte(new_ptr + i, memory.load_byte(ptr + i))
    memory.free(ptr)
    cpu.set_reg("a0", new_ptr)


BUILTINS: dict[str, Callable[["CPU", "Memory"], None]] = {
    "printf": builtin_printf,
    "strlen": builtin_strlen,
    "malloc": builtin_malloc,
    "free": builtin_free,
    "realloc": builtin_realloc,
}
