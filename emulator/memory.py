"""Byte-addressed memory with data, heap and stack regions."""


class MemoryAccessError(Exception):
    """Invalid memory access or allocation."""


class Memory:
    """Sparse little-endian memory; only the data, heap and stack regions are accessible."""

    def __init__(self, stack_size: int = 65536, heap_size: int = 65536, data_size: int = 65536):
        self._mem: dict[int, int] = {}

        self.heap_base = 0x10000000
        self.heap_limit = self.heap_base + heap_size
        self.data_base = 0x20000000
        self.data_limit = self.data_base + data_size
        # The stack grows down from stack_base (exclusive) to stack_limit.
        self.stack_base = 0x80000000
        self.stack_limit = self.stack_base - stack_size

        self._heap_next = self.heap_base               # start of the never-used heap
        self._allocated: dict[int, int] = {}           # block address -> size
        self._free_blocks: list[tuple[int, int]] = []  # (address, size), sorted, coalesced

    def _check(self, addr: int, access: str) -> None:
        if not (
            self.heap_base <= addr < self.heap_limit
            or self.data_base <= addr < self.data_limit
            or self.stack_limit <= addr < self.stack_base
        ):
            raise MemoryAccessError(f"Invalid {access} at 0x{addr:x}")

    def _check_aligned(self, addr: int) -> None:
        if addr % 4 != 0:
            raise MemoryAccessError(f"Unaligned word access at address 0x{addr:x}")

    def load_byte(self, addr: int) -> int:
        self._check(addr, "read")
        return self._mem.get(addr, 0)

    def store_byte(self, addr: int, value: int) -> None:
        self._check(addr, "write")
        self._mem[addr] = value & 0xFF

    def load_word(self, addr: int) -> int:
        """Load a signed 32-bit word."""
        self._check_aligned(addr)
        data = bytes(self.load_byte(addr + i) for i in range(4))
        return int.from_bytes(data, "little", signed=True)

    def store_word(self, addr: int, value: int) -> None:
        """Store the low 32 bits of value."""
        self._check_aligned(addr)
        for i, byte in enumerate((value & 0xFFFFFFFF).to_bytes(4, "little")):
            self.store_byte(addr + i, byte)

    def alloc(self, size: int) -> int:
        """Allocate size bytes (rounded up to whole words) on the heap; return the address."""
        if size <= 0:
            raise MemoryAccessError(f"Invalid allocation size: {size}")
        size = (size + 3) & ~3
        for i, (start, length) in enumerate(self._free_blocks):
            if length >= size:
                remainder = [(start + size, length - size)] if length > size else []
                self._free_blocks[i:i + 1] = remainder
                break
        else:
            start = self._heap_next
            if start + size > self.heap_limit:
                raise MemoryAccessError("Heap exhausted")
            self._heap_next = start + size
        self._allocated[start] = size
        return start

    def allocated_size(self, ptr: int) -> int:
        """Size of the live heap block that starts at ptr."""
        if ptr not in self._allocated:
            raise MemoryAccessError(f"0x{ptr:x} is not an allocated heap block")
        return self._allocated[ptr]

    def free(self, ptr: int) -> None:
        """Release a block returned by alloc, merging it with adjacent free blocks."""
        size = self.allocated_size(ptr)
        del self._allocated[ptr]

        merged: list[tuple[int, int]] = []
        for start, length in sorted([*self._free_blocks, (ptr, size)]):
            if merged and merged[-1][0] + merged[-1][1] == start:
                merged[-1] = (merged[-1][0], merged[-1][1] + length)
            else:
                merged.append((start, length))

        last_start, last_length = merged[-1]
        if last_start + last_length == self._heap_next:
            self._heap_next = last_start
            merged.pop()
        self._free_blocks = merged
