"""Binary sensor for heart rate broadcast connection state."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import HRCoordinator
from .sensor import HRBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up HR binary sensor entities."""
    coordinator: HRCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HRConnectedBinarySensor(coordinator)])


class HRConnectedBinarySensor(HRBaseEntity, BinarySensorEntity):
    """Indicates whether Home Assistant is connected to the HR broadcast."""

    _attr_name = "Connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_icon = "mdi:heart-flash"

    def __init__(self, coordinator: HRCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_connected"

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.get("connected"))
