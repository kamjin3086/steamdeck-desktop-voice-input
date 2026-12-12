"""Construct a pollable trigger source from hidraw, evdev key, or evdev axis configuration."""

from __future__ import annotations

import time
import select
from contextlib import ExitStack

from .hidraw import HidrawButton
from .trigger import TriggerWatcher


def poll_sources(sources, timeout):
    """Wait once for all sources, then update and aggregate their states."""
    was_pressed = any(source.pressed for source in sources)
    now = time.monotonic()
    for source in sources:
        source.prepare(now)
    fds = list(dict.fromkeys(fd for source in sources for fd in source.fds()))
    deadlines = [deadline for source in sources
                 if (deadline := source.deadline()) is not None]
    end = now + max(0.0, timeout)
    if deadlines:
        end = min(end, min(deadlines))
    try:
        ready, _, _ = select.select(fds, [], [], max(0.0, end - time.monotonic()))
    except InterruptedError:
        ready = []
    now = time.monotonic()
    for source in sources:
        source.process(ready, now)
    for source in sources:
        source.advance(time.monotonic())
    pressed = any(source.pressed for source in sources)
    if was_pressed != pressed:
        return ["press" if pressed else "release"]
    return []


class AnyTriggerSource:
    """Emit one hold-to-talk state while any configured trigger is held."""

    def __init__(self, triggers: list[dict], press_threshold: float,
                 release_threshold: float):
        if not triggers:
            raise ValueError("At least one activation trigger is required")
        key_codes = tuple(dict.fromkeys(int(trigger["code"]) for trigger in triggers
                                        if trigger.get("source") == "evdev-key"))
        self.sources = [make_single_source(trigger, press_threshold, release_threshold)
                        for trigger in triggers if trigger.get("source") != "evdev-key"]
        if key_codes:
            self.sources.append(TriggerWatcher(abs_codes=(), key_codes=key_codes,
                                               press_threshold=press_threshold,
                                               release_threshold=release_threshold))
        self.pressed = False
        self.value = 0.0
        self._stack = None
        self._boot_offset = None

    def __enter__(self):
        with ExitStack() as stack:
            for source in self.sources:
                stack.enter_context(source)
            self._stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        if self._stack is not None:
            return self._stack.__exit__(*exc)

    def poll(self, timeout=0.1):
        try:
            offset = time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
        except (AttributeError, OSError):
            offset = None
        if offset is not None and self._boot_offset is not None and offset - self._boot_offset > 0.5:
            was_pressed = self.pressed
            for source in self.sources:
                source.suspend()
            self._boot_offset = offset
            self.pressed = False
            self.value = 0.0
            if was_pressed:
                return ["release"]
        self._boot_offset = offset
        edges = poll_sources(self.sources, timeout)
        self.pressed = any(source.pressed for source in self.sources)
        self.value = max((source.value for source in self.sources), default=0.0)
        return edges


def make_single_source(trigger: dict, press_threshold: float = 0.30,
                       release_threshold: float = 0.12):
    source = (trigger or {}).get("source")
    if source == "hidraw":
        return HidrawButton(
            byte_index=int(trigger["byte"]),
            bit=int(trigger["bit"]),
            report_id=int(trigger.get("report_id", 1)),
        )
    if source == "evdev-abs":
        return TriggerWatcher(
            abs_codes=(int(trigger["code"]),),
            press_threshold=press_threshold,
            release_threshold=release_threshold,
        )
    if source == "evdev-key":
        return TriggerWatcher(
            abs_codes=(),
            key_codes=(int(trigger["code"]),),
            press_threshold=press_threshold,
            release_threshold=release_threshold,
        )
    raise ValueError(f"Unknown trigger source in config: {trigger!r}(run bind first)")


def make_source(trigger: dict | list[dict], press_threshold: float = 0.30,
                release_threshold: float = 0.12):
    if isinstance(trigger, list):
        return AnyTriggerSource(trigger, press_threshold, release_threshold)
    return make_single_source(trigger, press_threshold, release_threshold)
