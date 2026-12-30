"""Writable Nuki Opener doorbell suppression settings."""

from bleak import BleakError
from construct import ConstructError
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.exceptions import HomeAssistantError
from pyNukiBT import NukiErrorException

from .const import DOMAIN
from .entity import NukiEntity


async def async_setup_entry(hass, entry, async_add_entities):
    """Expose settings only for an Opener with PIN and library support."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.supports_doorbell_events and hasattr(
        coordinator.device, "set_doorbell_suppression"
    ):
        entities = [
            NukiSuppressionNumber(
                coordinator,
                "duration",
                "doorbell_suppression_duration",
                "Doorbell suppression duration",
                65535,
                unit_of_measurement=UnitOfTime.MILLISECONDS,
            ),
        ]
        if hasattr(coordinator.device, "set_ring_to_open_config"):
            entities.append(
                NukiSuppressionNumber(
                    coordinator,
                    "timeout",
                    "rto_timeout",
                    "Ring to Open timeout",
                    255,
                    unit_of_measurement=UnitOfTime.MINUTES,
                )
            )
        async_add_entities(entities)


class NukiSuppressionNumber(NukiEntity, NumberEntity):
    """Write one suppression setting and report the confirmed device value."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0
    _attr_native_step = 1

    def __init__(
        self, coordinator, parameter, key, name, maximum, *, unit_of_measurement=None
    ):
        super().__init__(coordinator)
        self._parameter = parameter
        self._key = key
        self._attr_name = name
        self._attr_unique_id = f"{coordinator.base_unique_id}-{key}-setting"
        self._attr_native_max_value = maximum
        self._attr_native_unit_of_measurement = unit_of_measurement

    @property
    def native_value(self):
        return self.device.advanced_config.get(self._key)

    async def async_set_native_value(self, value: float) -> None:
        if not 0 <= value <= self.native_max_value or value != int(value):
            raise HomeAssistantError("Enter a whole number within the allowed range")
        try:
            setter = (
                self.device.set_ring_to_open_config
                if self._parameter == "timeout"
                else self.device.set_doorbell_suppression
            )
            await setter(
                self.coordinator._security_pin, **{self._parameter: int(value)}
            )
        except (
            BleakError,
            ConstructError,
            NukiErrorException,
            TimeoutError,
            RuntimeError,
            ValueError,
        ) as err:
            raise HomeAssistantError("Could not verify the Opener setting") from err
        finally:
            self.coordinator.async_update_listeners()
