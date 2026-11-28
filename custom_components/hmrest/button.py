"""Buttons für ACTION-Datenpunkte (z.B. STOP, Tastendruck an der CCU) und die CCU-Sicherung."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .ccu_backup import ccu_device_info
from .const import ENTITY_PREFIX
from .entity import HmParamEntity, async_setup_platform
from .hub import HmRestError

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    async_setup_platform(hass, entry, async_add_entities, "button", lambda hub, spec: HmButton(hub, spec))
    hub = entry.runtime_data
    if hub.backup_supported:
        async_add_entities([HmCcuBackupButton(hub)])


class HmButton(HmParamEntity, ButtonEntity):
    def __init__(self, hub, spec) -> None:
        super().__init__(hub, spec, "button")

    async def async_press(self) -> None:
        await self._put(self.param.name, True)


class HmCcuBackupButton(ButtonEntity):
    """Startet eine CCU-Sicherung im Hintergrund (Ergebnis im Sensor „Letzte CCU-Sicherung“)."""

    _attr_has_entity_name = True
    _attr_name = "CCU-Sicherung erstellen"
    _attr_icon = "mdi:content-save-cog"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub) -> None:
        self.hub = hub
        self._attr_unique_id = f"{hub.entry.entry_id}:ccu_backup_button"
        self.entity_id = f"button.{ENTITY_PREFIX}_ccu_sicherung_erstellen"
        self._attr_device_info = ccu_device_info(hub)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.hub.backup.subscribe(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return not self.hub.backup.running

    async def async_press(self) -> None:
        async def run() -> None:
            try:
                await self.hub.backup.async_create()
            except HmRestError:
                pass  # schon protokolliert, Meldung und Event erzeugt

        # Dauert einige Minuten – nicht auf das Ende warten.
        self.hub.entry.async_create_background_task(self.hass, run(), "hmrest_ccu_backup")
