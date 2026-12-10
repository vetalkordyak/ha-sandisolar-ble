"""HaiPower BLE framing: AES128-CBC (zero padding) around Modbus RTU. Reads only (0x03/0x04).

Protocol per github.com/PiotrAuguscik/sandisolar-esp32.
"""
from __future__ import annotations

import asyncio
import struct

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

KEY = b"aohai03_aes16key"
IV = b"aohai03_aes16Ivs"
CHAR = "0000ff01-0000-1000-8000-00805f9b34fb"


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _pad(n: int) -> int:
    return max((n + 15) // 16 * 16, 32)


def _aes(data: bytes, encrypt: bool) -> bytes:
    c = Cipher(algorithms.AES(KEY), modes.CBC(IV))
    op = c.encryptor() if encrypt else c.decryptor()
    return op.update(data) + op.finalize()


def frame_size(logger: bytes, count: int) -> int:
    """Size of the reply frame for a read of `count` registers."""
    return 10 + _pad(len(logger) + 2 + 5 + 2 * count)


def build(logger: bytes, holding: bool, start: int, count: int, corr: int, slave: int = 1) -> bytes:
    rtu = struct.pack(">BBHH", slave, 0x03 if holding else 0x04, start, count)
    rtu += struct.pack("<H", crc16(rtu))
    plain = logger + struct.pack(">H", len(rtu)) + rtu
    plain += b"\0" * (_pad(len(plain)) - len(plain))
    ct = _aes(plain, True)
    frame = struct.pack(">HBBHBB", 8 + len(ct), 0, 1, len(ct) + 2, corr, 0x17) + ct
    return frame + struct.pack(">H", crc16(frame))


def parse(logger: bytes, frame: bytes, count: int, corr: int) -> list[int]:
    if len(frame) < 42 or (len(frame) - 10) % 16:
        raise ValueError(f"bad length {len(frame)}")
    if struct.unpack(">H", frame[-2:])[0] != crc16(frame[:-2]):
        raise ValueError("outer CRC")
    if frame[6] != corr or frame[7] != 0x17:
        raise ValueError("correlation/marker")
    plain = _aes(frame[8:-2], False)
    if not plain.startswith(logger):
        raise ValueError("identity")
    n = struct.unpack(">H", plain[len(logger):len(logger) + 2])[0]
    rtu = plain[len(logger) + 2:len(logger) + 2 + n]
    if len(rtu) < 5 or struct.unpack("<H", rtu[-2:])[0] != crc16(rtu[:-2]):
        raise ValueError("inner CRC")
    if rtu[1] & 0x80:
        raise ValueError(f"modbus exception {rtu[2]}")
    data = rtu[3:3 + rtu[2]]
    if len(data) != 2 * count:
        raise ValueError("register count")
    return list(struct.unpack(f">{count}H", data))


class Reader:
    """Sends read requests over an already-connected bleak client."""

    def __init__(self, client, logger: bytes) -> None:
        self.client, self.logger, self.corr = client, logger, 0
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    async def start(self) -> None:
        await self.client.start_notify(CHAR, lambda _c, d: self.queue.put_nowait(bytes(d)))

    def max_count(self) -> int:
        mtu = getattr(self.client, "mtu_size", 23) or 23
        n = 125
        while n > 1 and frame_size(self.logger, n) > mtu - 3:
            n -= 1
        return n

    async def read(self, start: int, count: int, holding: bool = False) -> list[int]:
        out: list[int] = []
        step = self.max_count()
        while count > 0:
            n = min(step, count)
            self.corr = self.corr % 254 + 1
            while not self.queue.empty():
                self.queue.get_nowait()
            await self.client.write_gatt_char(CHAR, build(self.logger, holding, start, n, self.corr), response=True)
            frame = await asyncio.wait_for(self.queue.get(), 10)
            out += parse(self.logger, frame, n, self.corr)
            start += n
            count -= n
        return out
