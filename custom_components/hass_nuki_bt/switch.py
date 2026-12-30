"""Nuki Opener mode switches."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from pyNukiBT import NukiConst, NukiOpenerConst

from .const import DOMAIN
from .entity import NukiEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.device.device_type != NukiConst.NukiDeviceType.OPENER:
        return
    entities = [NukiModeSwitch(coordinator, False), NukiModeSwitch(coordinator, True)]
    if coordinator.supports_doorbell_events and hasattr(coordinator.device, "set_ring_to_open_config"):
        entities.append(NukiRtoOnceSwitch(coordinator))
    async_add_entities(entities)


class NukiModeSwitch(NukiEntity, SwitchEntity):
    def __init__(self, coordinator, continuous):
        super().__init__(coordinator)
        self._continuous = continuous
        self._attr_name = "Continuous mode" if continuous else "Ring to Open"
        key = "continuous-mode" if continuous else "ring-to-open"
        self._attr_unique_id = f"{coordinator.base_unique_id}-{key}"

    @property
    def is_on(self):
        state = self.device.keyturner_state or {}
        if self._continuous:
            return state.get("nuki_state") == NukiConst.State.CONTINUOUS_MODE
        return state.get("lock_state") == NukiOpenerConst.LockState.RTO_ACTIVE

    async def _async_set_mode(self, enabled):
        actions = NukiOpenerConst.LockAction
        on, off = (actions.ACTIVATE_CM, actions.DEACTIVATE_CM) if self._continuous else (
            actions.ACTIVATE_RTO, actions.DEACTIVATE_RTO
        )
        await self.async_lock_action(on if enabled else off)
        await self.device.update_state()
        self.coordinator.async_update_listeners()
        if self.is_on != enabled:
            raise HomeAssistantError("Opener did not confirm the requested mode")

    async def async_turn_on(self, **kwargs):
        await self._async_set_mode(True)

    async def async_turn_off(self, **kwargs):
        await self._async_set_mode(False)


class NukiRtoOnceSwitch(NukiEntity, SwitchEntity):
    _attr_name = "Disable Ring to Open after ring"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}-disable-rto-after-ring"

    @property
    def is_on(self):
        value = self.device.advanced_config.get("disable_rto_after_ring")
        return None if value is None else bool(value)

    async def _async_set_once(self, enabled):
        try:
            await self.device.set_ring_to_open_config(
                self.coordinator._security_pin, disable_after_ring=int(enabled)
            )
        finally:
            self.coordinator.async_update_listeners()

    async def async_turn_on(self, **kwargs):
        await self._async_set_once(True)

    async def async_turn_off(self, **kwargs):
        await self._async_set_once(False)
