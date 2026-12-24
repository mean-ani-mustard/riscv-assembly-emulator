"""Parser: assembly source -> instructions, code labels and data directives."""

import re
from typing import Callable

from emulator.builtins import BUILTINS
from emulator.types import MIN_INT32, DataDirective, Instruction, Operand, OperandKind


class ParseError(Exception):
    """Invalid assembly source."""


_REGISTER_RE = re.compile(r"zero|sp|a([0-9]+)", re.IGNORECASE)
_LABEL_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LABEL_DEF_RE = re.compile(r"\s*([^\s:,]+)\s*:")
_CONSTANT_RE = re.compile(r"[+-]?(?:0x[0-9a-f]+|[0-9]+)", re.IGNORECASE)
_STRING_RE = re.compile(
    r'\.string\s+([^\s,"]+)(?:\s*,\s*|\s+)"((?:[^"\\]|\\.)*)"', re.IGNORECASE
)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"'}


def _strip_comment(line: str) -> str:
    """Drop a # or ; comment, unless the character is inside a string literal."""
    in_string = False
    i = 0
    while i < len(line):
        char = line[i]
        if in_string and char == "\\":
            i += 1
        elif char == '"':
            in_string = not in_string
        elif char in "#;" and not in_string:
            return line[:i]
        i += 1
    return line


def _parse_constant(token: str) -> int:
    """Parse a decimal or 0x-prefixed hexadecimal integer that fits in 32 bits."""
    if not _CONSTANT_RE.fullmatch(token):
        raise ValueError(f"Invalid operand: {token}")
    value = int(token, 16 if "x" in token.lower() else 10)
    if not MIN_INT32 <= value <= 0xFFFFFFFF:
        raise ValueError(f"Constant does not fit in 32 bits: {token}")
    return value


def _parse_operand(token: str) -> Operand:
    if match := _REGISTER_RE.fullmatch(token):
        number = match.group(1)
        return Operand.reg(f"a{int(number)}" if number else token.lower())
    if _LABEL_RE.fullmatch(token):
        return Operand.label(token)
    return Operand.imm(_parse_constant(token))


def _parse_directive(line: str, define_label: Callable[[str], str]) -> DataDirective:
    name, *args = line.replace(",", " ").split()
    name = name.lower()
    if name == ".string":
        match = _STRING_RE.fullmatch(line)
        if not match:
            raise ValueError('.string requires: .string label "text"')
        text = re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(0)), match.group(2))
        return DataDirective("string", define_label(match.group(1)), text)
    if name == ".word":
        if len(args) < 2:
            raise ValueError(".word requires: .word label value [value ...]")
        return DataDirective("word", define_label(args[0]), [_parse_constant(v) for v in args[1:]])
    raise ValueError(f"Unknown directive: {name}")


def parse_program(source: str) -> tuple[list[Instruction], dict[str, int], list[DataDirective]]:
    """Parse source into (instructions, code label addresses, data directives)."""
    instructions: list[Instruction] = []
    code_labels: dict[str, int] = {}
    data_directives: list[DataDirective] = []
    defined: set[str] = set()

    def define_label(name: str) -> str:
        if not _LABEL_RE.fullmatch(name) or _REGISTER_RE.fullmatch(name):
            raise ValueError(f"Invalid label: {name}")
        if name in BUILTINS:
            raise ValueError(f"Invalid label: {name} is a built-in function")
        if name in defined:
            raise ValueError(f"Duplicate label: {name}")
        defined.add(name)
        return name

    for line_no, line in enumerate(source.splitlines(), 1):
        try:
            line = _strip_comment(line)
            while match := _LABEL_DEF_RE.match(line):
                code_labels[define_label(match.group(1))] = len(instructions) * 4
                line = line[match.end():]
            line = line.strip()
            if line.startswith("."):
                data_directives.append(_parse_directive(line, define_label))
            elif line:
                mnemonic, *operands = line.replace(",", " ").split()
                instructions.append(
                    Instruction(mnemonic.upper(), tuple(map(_parse_operand, operands)), line_no)
                )
        except ValueError as error:
            raise ParseError(f"line {line_no}: {error}") from None

    for instr in instructions:
        for operand in instr.operands:
            if (
                operand.kind is OperandKind.LABEL
                and operand.value not in defined
                and operand.value not in BUILTINS
            ):
                raise ParseError(f"line {instr.line}: Undefined label: {operand.value}")

    return instructions, code_labels, data_directives
