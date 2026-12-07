"""The remover of a one-time listener must be safe after the event has fired."""
import asyncio

from custom_components.cozify_han.sensor import listen_once_safe


class FakeBus:
    def __init__(self):
        self.listeners = []

    def async_listen_once(self, event_type, cb):
        self.listeners.append(cb)

        def unsub():
            self.listeners.remove(cb)       # raises ValueError when already gone, like Home Assistant
        return unsub

    async def fire(self, event):
        cb = self.listeners.pop(0)          # a one-time listener removes itself when it fires
        await cb(event)


class FakeHass:
    def __init__(self):
        self.bus = FakeBus()


def test_remove_after_fire_is_silent():
    hass, seen = FakeHass(), []

    async def cb(event):
        seen.append(event)

    remove = listen_once_safe(hass, "homeassistant_started", cb)
    asyncio.run(hass.bus.fire("started"))
    remove()                                # used to raise ValueError
    remove()
    assert seen == ["started"]


def test_remove_before_fire_removes_listener():
    hass = FakeHass()

    async def cb(event):
        raise AssertionError("must not run")

    listen_once_safe(hass, "homeassistant_started", cb)()
    assert hass.bus.listeners == []
