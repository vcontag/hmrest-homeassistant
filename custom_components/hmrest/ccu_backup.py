"""CCU-Sicherung (.sbk) über HM-REST (POST /api/backup, ab HM-REST 1.8.0).

Die Sicherungen landen unter /config/ccu_backups/<ccu>/ und sind damit automatisch
Teil der Home-Assistant-Sicherung. Ältere Dateien werden nach der eingestellten Anzahl gelöscht.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
import logging
import os
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util import dt as dt_util, slugify

from .const import BACKUP_DIR, BACKUP_EVENT, CONF_BACKUP_KEEP, DEFAULT_BACKUP_KEEP, DOMAIN

if TYPE_CHECKING:
    from .hub import HmRestHub

_LOGGER = logging.getLogger(__name__)

_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")


def ccu_device_info(hub: HmRestHub) -> DeviceInfo:
    """Gerät „CCU“ für Sicherungs-Button und -Sensor."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{hub.entry.entry_id}_ccu")},
        name="CCU",
        manufacturer="eQ-3",
        model="HomeMatic-Zentrale",
        sw_version=f"HM-REST {hub.addon_version}" if hub.addon_version else None,
        configuration_url=hub.api.base,
    )


class CcuBackupManager:
    """Erstellt, speichert und rotiert CCU-Sicherungen einer CCU."""

    def __init__(self, hass: HomeAssistant, hub: HmRestHub) -> None:
        self.hass = hass
        self.hub = hub
        host = hub.entry.data.get("host", "ccu")
        self.folder = Path(hass.config.path(BACKUP_DIR, slugify(str(host)) or "ccu"))
        self.running = False
        self.last_success: datetime | None = None
        self.last_file: str | None = None
        self.last_size: int | None = None
        self.last_error: str | None = None
        self.last_attempt: datetime | None = None
        self.count = 0
        self._lock = asyncio.Lock()
        self._listeners: set[Callable[[], None]] = set()

    @property
    def keep(self) -> int:
        return int(self.hub.entry.options.get(CONF_BACKUP_KEEP, DEFAULT_BACKUP_KEEP))

    def subscribe(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(cb)
        return lambda: self._listeners.discard(cb)

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Fehler beim Aktualisieren der Sicherungs-Entität")

    # ---------- Bestand ----------

    def _scan(self) -> tuple[list[Path], Path | None]:
        if not self.folder.is_dir():
            return [], None
        files = sorted(self.folder.glob("*.sbk"), key=lambda p: p.stat().st_mtime)
        return files, (files[-1] if files else None)

    async def async_load(self) -> None:
        """Vorhandene Sicherungen beim Start einlesen (für den Sensor)."""
        files, newest = await self.hass.async_add_executor_job(self._scan)
        self.count = len(files)
        if newest is not None:
            st = await self.hass.async_add_executor_job(newest.stat)
            self.last_success = dt_util.utc_from_timestamp(st.st_mtime)
            self.last_file, self.last_size = newest.name, st.st_size

    def _rotate(self, keep: int) -> list[str]:
        files, _ = self._scan()
        removed = []
        for p in files[: max(0, len(files) - keep)]:
            try:
                p.unlink()
                removed.append(p.name)
            except OSError as err:
                _LOGGER.warning("Alte CCU-Sicherung %s nicht gelöscht: %s", p.name, err)
        return removed

    # ---------- Sicherung ----------

    async def async_create(self, keep: int | None = None, notify_on_error: bool = True) -> dict[str, Any]:
        """Sicherung von der CCU holen. Wirft HmRestError bei Fehlern."""
        from .hub import HmRestError

        if self._lock.locked():
            raise HmRestError("Es läuft bereits eine CCU-Sicherung")
        async with self._lock:
            self.running = True
            self.last_attempt = dt_util.utcnow()
            self._notify()
            part = self.folder / f".download-{os.getpid()}.part"
            try:
                await self.hass.async_add_executor_job(lambda: self.folder.mkdir(parents=True, exist_ok=True))
                fh = await self.hass.async_add_executor_job(part.open, "wb")
                try:

                    async def write(chunk: bytes) -> None:
                        await self.hass.async_add_executor_job(fh.write, chunk)

                    name, size = await self.hub.api.download_backup(write)
                finally:
                    await self.hass.async_add_executor_job(fh.close)
                name = _SAFE_NAME.sub("_", os.path.basename(name or "")) or (
                    f"ccu-{dt_util.now().strftime('%Y-%m-%d-%H%M')}.sbk"
                )
                if not name.endswith(".sbk"):
                    name += ".sbk"
                target = self.folder / name
                await self.hass.async_add_executor_job(part.replace, target)
                removed = await self.hass.async_add_executor_job(self._rotate, keep or self.keep)
                files, _ = await self.hass.async_add_executor_job(self._scan)
            except HmRestError as err:
                await self.hass.async_add_executor_job(lambda: part.unlink(missing_ok=True))
                self._failed(str(err), notify_on_error)
                raise
            except OSError as err:
                await self.hass.async_add_executor_job(lambda: part.unlink(missing_ok=True))
                msg = f"Speichern fehlgeschlagen: {err}"
                self._failed(msg, notify_on_error)
                raise HmRestError(msg) from err
            finally:
                self.running = False

            self.last_success = dt_util.utcnow()
            self.last_file, self.last_size, self.last_error = name, size, None
            self.count = len(files)
            result = {
                "success": True,
                "file": name,
                "path": str(target),
                "size": size,
                "removed": removed,
                "host": self.hub.entry.data.get("host"),
            }
            _LOGGER.info("CCU-Sicherung gespeichert: %s (%d Bytes)", target, size)
            self.hass.bus.async_fire(BACKUP_EVENT, result)
            persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_backup_{self.hub.entry.entry_id}")
            self._notify()
            return result

    def _failed(self, msg: str, notify: bool) -> None:
        self.running = False
        self.last_error = msg
        _LOGGER.error("CCU-Sicherung fehlgeschlagen: %s", msg)
        self.hass.bus.async_fire(
            BACKUP_EVENT, {"success": False, "error": msg, "host": self.hub.entry.data.get("host")}
        )
        if notify:
            persistent_notification.async_create(
                self.hass,
                f"Die Sicherung der CCU ist fehlgeschlagen:\n\n{msg}",
                title="CCU-Sicherung fehlgeschlagen",
                notification_id=f"{DOMAIN}_backup_{self.hub.entry.entry_id}",
            )
        self._notify()
