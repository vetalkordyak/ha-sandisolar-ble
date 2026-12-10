from __future__ import annotations

import voluptuous as vol
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigFlow

DOMAIN = "sandisolar_ble"


class SandisolarFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._name: str | None = None

    async def async_step_bluetooth(self, info: BluetoothServiceInfoBleak):
        await self.async_set_unique_id(info.name)
        self._abort_if_unique_id_configured()
        self._name = info.name
        self.context["title_placeholders"] = {"name": info.name}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title=self._name, data={"logger": self._name})
        return self.async_show_form(step_id="confirm", description_placeholders={"name": self._name})

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            name = user_input["logger"].strip()
            await self.async_set_unique_id(name)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=name, data={"logger": name})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({vol.Required("logger", default=""): str}))
