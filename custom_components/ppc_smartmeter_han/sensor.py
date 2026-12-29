from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PpcSmartmeterHanCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: PpcSmartmeterHanCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SmartmeterEnergySensor(coordinator, entry)])


class SmartmeterEnergySensor(
    CoordinatorEntity[PpcSmartmeterHanCoordinator], SensorEntity
):
    """Total energy counter sensor from HAN service."""

    _attr_has_entity_name = True
    _attr_translation_key = "meter_reading"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(
        self, coordinator: PpcSmartmeterHanCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_kwh"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="PPC (Power Plus Communications AG)",
            model="Smartmeter Gateway",
        )

    @property
    def native_value(self) -> float | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.kwh

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.coordinator.data is None:
            return {}
        return {
            "meter_timestamp": self.coordinator.data.timestamp,
            "meter_id": self.coordinator.data.meter_id,
            "status": self.coordinator.data.status,
            "obis": self.coordinator.data.obis,
        }
