"""Nuki Opener mode switches."""

import asyncio
import logging

from bleak import BleakError
from construct import ConstructError
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from pyNukiBT import NukiConst, NukiErrorException, NukiOpenerConst

from .const import DOMAIN
from .entity import NukiEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if coordinator.device.device_type != NukiConst.NukiDeviceType.OPENER:
        return
    entities = [NukiModeSwitch(coordinator, False), NukiModeSwitch(coordinator, True)]
    if coordinator.supports_doorbell_events and hasattr(coordinator.device, "set_ring_to_open_config"):
        entities.append(NukiRtoOnceSwitch(coordinator))
    if coordinator.supports_doorbell_events and hasattr(
        coordinator.device, "set_doorbell_suppression"
    ):
        write_lock = asyncio.Lock()
        entities.extend(
            NukiSuppressionSwitch(coordinator, bit, key, write_lock)
            for bit, key in (
                (4, "suppress_on_ring"),
                (2, "suppress_in_rto"),
                (1, "suppress_in_continuous_mode"),
            )
        )
    async_add_entities(entities)


class NukiSuppressionSwitch(NukiEntity, SwitchEntity):
    """Control one bit of the Opener's doorbell suppression mask."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, bit, key, write_lock):
        super().__init__(coordinator)
        self._bit = bit
        self._write_lock = write_lock
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.base_unique_id}-{key}"

    @property
    def is_on(self):
        mask = self.device.advanced_config.get("doorbell_suppression")
        return None if mask is None else bool(mask & self._bit)

    async def _async_set_suppression(self, enabled):
        async with self._write_lock:
            try:
                await self.device.update_config()
                mask = self.device.advanced_config.get("doorbell_suppression")
                if mask is None:
                    raise HomeAssistantError("Opener suppression mask is unavailable")
                new_mask = mask | self._bit if enabled else mask & ~self._bit
                if new_mask != mask:
                    await self.device.set_doorbell_suppression(
                        self.coordinator._security_pin, mask=new_mask
                    )
            except (
                BleakError,
                ConstructError,
                NukiErrorException,
                TimeoutError,
                RuntimeError,
                ValueError,
            ) as err:
                raise HomeAssistantError(
                    "Could not verify the Opener suppression setting"
                ) from err
            finally:
                self.coordinator.async_update_listeners()

    async def async_turn_on(self, **kwargs):
        await self._async_set_suppression(True)

    async def async_turn_off(self, **kwargs):
        await self._async_set_suppression(False)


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
        action = on if enabled else off
        stage = "action and activity-log follow-up"
        _LOGGER.debug("Opener mode: requested %s", action.name)
        try:
            await self.async_lock_action(action)
            _LOGGER.debug("Opener mode: %s action flow returned", action.name)
            stage = "state refresh"
            await self.device.update_state()
        except Exception as err:
            _LOGGER.debug(
                "Opener mode: %s failed during %s (%s)",
                action.name,
                stage,
                type(err).__name__,
            )
            raise
        self.coordinator.async_update_listeners()
        state = self.device.keyturner_state or {}
        confirmed = self.is_on
        _LOGGER.debug(
            "Opener mode: %s readback: nuki_state=%s, lock_state=%s, "
            "requested_on=%s, observed_on=%s",
            action.name,
            state.get("nuki_state"),
            state.get("lock_state"),
            enabled,
            confirmed,
        )
        if confirmed != enabled:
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
