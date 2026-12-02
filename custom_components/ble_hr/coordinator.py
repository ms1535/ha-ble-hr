"""BLE coordinator for Heart Rate (HRP) broadcasters."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    BATTERY_LEVEL_UUID,
    DOMAIN,
    HR_MEASUREMENT_UUID,
    STALE_HR_SECONDS,
)
from .parser import parse_heart_rate

_LOGGER = logging.getLogger(__name__)


class HRCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Manage BLE connection and heart rate telemetry for an HR broadcaster."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{address}",
        )
        self.address = address.upper()
        self.device_name = name
        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._last_notify_ts: float = 0.0
        self._stale_task: asyncio.Task | None = None
        self._unsub_bt: callback | None = None
        self._last_device: Any = None
        self._last_device_ts: float = 0.0
        self._stopped = False
        self.data: dict[str, Any] = {
            "heart_rate": None,
            "battery": None,
            "connected": False,
        }

    async def async_start(self) -> None:
        """Start listening for BLE advertisements from this device."""
        self._unsub_bt = bluetooth.async_register_callback(
            self.hass,
            self._handle_bluetooth_event,
            {"address": self.address},
            BluetoothScanningMode.ACTIVE,
        )
        # If the device is already advertising, connect right away
        if bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        ):
            self.hass.async_create_task(self._async_connect())

    async def async_stop(self) -> None:
        """Disconnect and stop listening."""
        self._stopped = True
        if self._unsub_bt:
            self._unsub_bt()
            self._unsub_bt = None
        if self._stale_task:
            self._stale_task.cancel()
            self._stale_task = None
        if self._client and self._client.is_connected:
            try:
                await self._client.disconnect()
            except BleakError:
                pass
        self._client = None

    @callback
    def _handle_bluetooth_event(
        self,
        service_info: BluetoothServiceInfoBleak,
        change: BluetoothChange,
    ) -> None:
        """Reconnect whenever the device wakes up and advertises."""
        if self._stopped:
            return
        _LOGGER.warning(
            "ble_hr diag: advertisement callback for %s rssi=%s",
            self.address,
            service_info.rssi,
        )
        self._last_device = service_info.device
        self._last_device_ts = time.monotonic()
        if self._client is None or not self._client.is_connected:
            self.hass.async_create_task(self._async_connect())

    async def _async_connect(self) -> None:
        """Establish a GATT connection and subscribe to HR notifications."""
        if self._stopped or self._connect_lock.locked():
            return
        async with self._connect_lock:
            if self._client and self._client.is_connected:
                return
            ble_device = None
            if (
                self._last_device is not None
                and time.monotonic() - self._last_device_ts < 30
            ):
                ble_device = self._last_device
            if ble_device is None:
                ble_device = bluetooth.async_ble_device_from_address(
                    self.hass, self.address, connectable=True
                )
            if not ble_device:
                _LOGGER.warning(
                    "ble_hr diag: no connectable device found for %s", self.address
                )
                return
            try:
                _LOGGER.warning("ble_hr diag: connecting to %s", self.address)
                client = await establish_connection(
                    BleakClient,
                    ble_device,
                    self.device_name,
                    disconnected_callback=self._on_disconnect,
                    max_attempts=3,
                )
                self._client = client

                # Some watches refuse GATT access until bonded; try pairing
                try:
                    pair_result = await client.pair()
                    _LOGGER.warning("ble_hr diag: pair() -> %r", pair_result)
                except Exception as pair_err:  # noqa: BLE001
                    _LOGGER.warning("ble_hr diag: pair() failed: %s", pair_err)

                # Read battery level if exposed
                battery = self.data.get("battery")
                try:
                    raw_batt = await client.read_gatt_char(BATTERY_LEVEL_UUID)
                    if raw_batt:
                        battery = int(raw_batt[0])
                except Exception:
                    pass

                try:
                    await client.start_notify(HR_MEASUREMENT_UUID, self._on_hr_notify)
                except Exception as notify_err:
                    _LOGGER.warning(
                        "ble_hr diag: start_notify failed for %s: %s",
                        self.address,
                        notify_err,
                    )
                    raise
                self._update_state(connected=True, battery=battery)
                _LOGGER.warning(
                    "ble_hr diag: connected and subscribed to HR for %s", self.address
                )
            except Exception as err:
                _LOGGER.warning("HR connection to %s failed: %s", self.address, err)
                self._client = None

    @callback
    def _on_disconnect(self, _client: BleakClient) -> None:
        """Clear heart rate when the device stops broadcasting/disconnects."""
        _LOGGER.debug("HR device %s disconnected", self.address)
        self._client = None
        self._update_state(heart_rate=None, connected=False)

    @callback
    def _on_hr_notify(self, _sender: Any, data: bytearray) -> None:
        """Handle incoming 0x2A37 heart rate measurement notifications."""
        sample = parse_heart_rate(data)
        if sample is None:
            return
        self._last_notify_ts = time.monotonic()
        self._schedule_stale_check()
        self._update_state(heart_rate=sample.bpm, connected=True)

    def _schedule_stale_check(self) -> None:
        """Mark heart rate unknown if notifications stall while connected."""
        if self._stale_task and not self._stale_task.done():
            self._stale_task.cancel()

        async def _watchdog() -> None:
            await asyncio.sleep(STALE_HR_SECONDS)
            if time.monotonic() - self._last_notify_ts >= STALE_HR_SECONDS:
                self._update_state(heart_rate=None)

        self._stale_task = self.hass.async_create_task(_watchdog())

    @callback
    def _update_state(self, **kwargs: Any) -> None:
        new_data = dict(self.data)
        new_data.update(kwargs)
        self.async_set_updated_data(new_data)
