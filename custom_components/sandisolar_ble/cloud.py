"""Optional: switch the logger's Bluetooth back on through the vendor (HaiPower) cloud.

The logger turns Bluetooth off after about 30 minutes without traffic and after a restart. It is turned
back on by a 0 -> 1 change of inverter holding register 231 (the app's "Bluetooth Enabled -> Set"), which
the cloud can do through the logger's Wi-Fi connection. The integration only logs in, looks the logger up
in the account's device list, reads register 231 and writes it. Nothing else is read from or sent to the cloud.

Observed on AA05_1012: register 231 reads 0x0001 while Bluetooth is on and 0x0000 after it was switched
off; writing 0 switches Bluetooth off, writing 1 after 0 switches it on. The flag may stay 1 when the
logger stopped Bluetooth by itself, so "1" does not prove that Bluetooth is running.
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
from typing import Any

import aiohttp

SERVERS = {"eu": "https://eu.aohaidigitalpower.com", "global": "https://cloud.aohaidigitalpower.com"}
BLUETOOTH_REGISTER = 231
TIMEOUT = aiohttp.ClientTimeout(total=30)


class CloudError(Exception):
    """Request failed or was rejected by the cloud (e.g. the logger is offline)."""


class CloudAuthError(CloudError):
    """The cloud answered the login request with a rejection (most likely a wrong account or password)."""


def password_hash(password: str) -> str:
    """The cloud expects the lowercase hex MD5 of the password (it works like the password itself)."""
    return hashlib.md5(password.encode(), usedforsecurity=False).hexdigest()


class Cloud:
    """Client for one account. Give it its own session: the login uses session cookies."""

    def __init__(self, session: aiohttp.ClientSession, server: str, user: str, pw_hash: str) -> None:
        self.session, self.base, self.user, self.pw_hash = session, SERVERS[server], user, pw_hash
        self.headers: dict[str, str] = {}

    async def _data(self, resp: aiohttp.ClientResponse) -> Any:
        resp.raise_for_status()
        body = await resp.json(content_type=None)
        if not isinstance(body, dict):
            raise CloudError("unexpected answer")
        if body.get("code") != 200:
            raise CloudError(str(body.get("msg") or f"code {body.get('code')}"))
        return body.get("data")

    async def login(self) -> None:
        self.headers = {}
        self.session.cookie_jar.clear()
        async with self.session.get(f"{self.base}/auth/getCode", timeout=TIMEOUT) as resp:
            resp.raise_for_status()
        cookie = next((c for c in self.session.cookie_jar if c.key == "cookie_check_code"), None)
        if cookie is None:
            raise CloudError("no session cookie")
        try:
            payload = cookie.value.split(".")[1]
            code = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["user_id"]
        except (IndexError, KeyError, TypeError, ValueError) as err:
            raise CloudError("unexpected session cookie") from err
        form = {"code": str(code), "userName": self.user, "password": self.pw_hash}
        async with self.session.post(f"{self.base}/auth/doLogin", data=form, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            body = await resp.json(content_type=None)
        if not isinstance(body, dict):
            raise CloudError("unexpected login answer")
        if body.get("code") != 200:
            raise CloudAuthError(str(body.get("msg") or f"code {body.get('code')}"))
        data = body.get("data")
        if not isinstance(data, dict) or "id" not in data:
            raise CloudError("unexpected login answer")
        self.headers = {"system_hid": str(data["id"]), "Accept": "application/json", "Referer": self.base + "/"}

    async def _address(self, logger: str) -> int:
        params = {"id": 0, "offset": 0, "pageNum": 1, "pageSize": 200, "type": 0}
        async with self.session.get(f"{self.base}/view/device/list", params=params, headers=self.headers,
                                    timeout=TIMEOUT) as resp:
            data = await self._data(resp)
        rows = data.get("rows") if isinstance(data, dict) else None
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("csn") == logger:
                try:
                    return int(row.get("addr") or 1)
                except (TypeError, ValueError) as err:
                    raise CloudError("unexpected device list") from err
        raise CloudError(f"logger {logger} is not in this cloud account")

    async def bluetooth_register(self, logger: str) -> tuple[int, int]:
        """Return (Modbus address, value of register 231). Raises CloudError when the logger is offline."""
        addr = await self._address(logger)
        form = {"csn": logger, "addr": addr, "start": BLUETOOTH_REGISTER, "end": BLUETOOTH_REGISTER, "type": 3}
        async with self.session.post(f"{self.base}/view/hard/multSeek", data=form, headers=self.headers,
                                     timeout=TIMEOUT) as resp:
            data = str(await self._data(resp) or "").strip()
        try:
            (value,) = struct.unpack(">H", bytes.fromhex(data[:4]))
        except (ValueError, struct.error) as err:
            raise CloudError("logger did not answer") from err
        return addr, value

    async def write_bluetooth(self, logger: str, addr: int, value: int) -> None:
        form = {"csn": logger, "addr": addr, "register": BLUETOOTH_REGISTER, "value": 1 if value else 0}
        async with self.session.post(f"{self.base}/view/hard/setOneRegister", data=form, headers=self.headers,
                                     timeout=TIMEOUT) as resp:
            await self._data(resp)
