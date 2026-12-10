#!/usr/bin/env python3
"""Builds the three stand-ins for the SMART Sniffer agent used by nas-app/tests/run_tests.sh.

Each file is a minimal static Linux x86-64 ELF program (one PT_LOAD segment, no libc) that prints
"dummy agent gestartet" and then:
  normal  waits in pause() until it gets a signal (SIGTERM ends it)          - a well-behaved agent
  crash   exits at once with status 3                                        - an agent that dies right after start
  noterm  ignores SIGTERM (rt_sigaction SIG_IGN), then waits in pause()      - an agent that only SIGKILL stops
The tests run them inside a Debian amd64 container, so x86-64 is enough.
Usage: python3 nas-app/tests/dummies/make_dummies.py [--check]   (--check compares with the files in this folder)
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = 0x400000
CODE_AT = 0x78  # 64-byte ELF header + one 56-byte program header
MESSAGE = b"dummy agent gestartet\n"


def mov_eax(n: int) -> bytes:
    return b"\xb8" + struct.pack("<I", n)


def mov_edi(n: int) -> bytes:
    return b"\xbf" + struct.pack("<I", n)


def lea_rsi_rip(offset: int) -> bytes:
    return b"\x48\x8d\x35" + struct.pack("<i", offset)


SYSCALL = b"\x0f\x05"


def write_message(distance_after_lea: int) -> bytes:
    # write(1, MESSAGE, len(MESSAGE)); rsi points distance_after_lea bytes behind the end of the lea
    return mov_eax(1) + mov_edi(1) + lea_rsi_rip(distance_after_lea) + b"\xba" + struct.pack("<I", len(MESSAGE)) + SYSCALL


PAUSE_LOOP = mov_eax(34) + SYSCALL + b"\xeb\xf7"  # pause(); jmp back to "mov eax, 34"
EXIT_3 = mov_eax(60) + mov_edi(3) + SYSCALL  # exit(3)


def program(kind: str) -> bytes:
    if kind == "normal":
        code = write_message(len(b"\xba") + 4 + len(SYSCALL) + len(PAUSE_LOOP)) + PAUSE_LOOP
        return code + MESSAGE
    if kind == "crash":
        code = write_message(len(b"\xba") + 4 + len(SYSCALL) + len(EXIT_3)) + EXIT_3
        return code + MESSAGE
    # noterm: rt_sigaction(SIGTERM, &act, NULL, 8) with act.sa_handler = SIG_IGN, then like "normal"
    sigaction = struct.pack("<QQQQ", 1, 0, 0, 0)  # sa_handler = SIG_IGN, sa_flags, sa_restorer, sa_mask
    tail = write_message(len(b"\xba") + 4 + len(SYSCALL) + len(PAUSE_LOOP)) + PAUSE_LOOP
    after_lea = b"\x31\xd2" + b"\x41\xba" + struct.pack("<I", 8) + SYSCALL + tail + MESSAGE
    head = mov_eax(13) + mov_edi(15) + lea_rsi_rip(len(after_lea))
    return head + after_lea + sigaction


def elf(body: bytes) -> bytes:
    size = CODE_AT + len(body)
    header = b"\x7fELF" + bytes([2, 1, 1, 0]) + bytes(8)
    header += struct.pack("<HHIQQQIHHHHHH", 2, 0x3E, 1, BASE + CODE_AT, 0x40, 0, 0, 0x40, 0x38, 1, 0, 0, 0)
    phdr = struct.pack("<IIQQQQQQ", 1, 5, 0, BASE, BASE, size, size, 0x1000)
    return header + phdr + body


def main() -> int:
    check = "--check" in sys.argv
    differs = []
    for kind in ("normal", "crash", "noterm"):
        data = elf(program(kind))
        path = HERE / kind
        if check:
            if path.read_bytes() != data:
                differs.append(kind)
        else:
            path.write_bytes(data)
            path.chmod(0o755)
        print(f"{kind}: {len(data)} bytes{' (differs)' if kind in differs else ''}")
    return 1 if differs else 0


if __name__ == "__main__":
    sys.exit(main())
