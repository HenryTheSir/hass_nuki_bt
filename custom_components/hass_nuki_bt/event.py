"""Doorbell events for Nuki Openers."""

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN
from .entity import NukiEntity


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up doorbell events for an Opener with a configured PIN."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.supports_doorbell_events:
        async_add_entities([NukiDoorbellEvent(coordinator)])


class NukiDoorbellEvent(NukiEntity, EventEntity):
    """Report newly observed doorbell rings."""

    _attr_name = "Doorbell"
    _attr_device_class = EventDeviceClass.DOORBELL
    _attr_event_types = ["ring"]

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}-doorbell"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, self.coordinator.doorbell_signal, self._async_ring
            )
        )

    @callback
    def _async_ring(self, index: int) -> None:
        self._trigger_event("ring", {"log_index": index})
        self.async_write_ha_state()
