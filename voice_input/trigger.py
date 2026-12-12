"""Watch Linux keys and trigger axes with hysteresis and release debounce. Steam Input mappings determine which events are exposed."""

from __future__ import annotations

import os
import time

from . import evdevraw as ev


DEFAULT_ABS_CODES = (ev.ABS_Z,)
DEFAULT_KEY_CODES = ()


class TriggerWatcher:
    """Discover devices and emit trigger edges using thresholds and release grace."""

    def __init__(
        self,
        abs_codes: tuple[int, ...] = DEFAULT_ABS_CODES,
        key_codes: tuple[int, ...] = DEFAULT_KEY_CODES,
        press_threshold: float = 0.35,
        release_threshold: float = 0.15,
        release_grace: float = 0.05,
        device_paths: list[str] | None = None,
        verbose: bool = False,
    ):
        self.abs_codes = abs_codes
        self.key_codes = key_codes
        self.press_threshold = press_threshold
        self.release_threshold = release_threshold
        self.release_grace = release_grace
        self.verbose = verbose
        self.devices: list[ev.Device] = []
        self._paths = device_paths
        self.pressed = False
        self.value = 0.0
        self._below_since: float | None = None
        self._key_down: set[tuple[str, int]] = set()
        self._next_discovery = 0.0
        self._blocked = set()
        self._dropped = set()
        self._snapshot_retry = set()
        self._resumed = False
        self._axes_blocked = set()


    def _remove(self, dev):
        self.devices.remove(dev)
        self._key_down = {key for key in self._key_down if key[0] != dev.path}
        self._blocked = {key for key in self._blocked if key[0] != dev.path}
        self._dropped.discard(dev.path)
        self._snapshot_retry.discard(dev.path)
        self._axes_blocked = {key for key in self._axes_blocked if key[0] != dev.path}
        dev.close()

    def _discover(self):
        paths = set(ev.device_paths())
        for dev in list(self.devices):
            try:
                current, opened = os.stat(dev.path), os.fstat(dev.fd)
                same = (current.st_dev, current.st_ino, current.st_rdev) == (opened.st_dev, opened.st_ino, opened.st_rdev)
            except OSError:
                same = False
            if dev.path not in paths or not same:
                self._remove(dev)
        existing = {dev.path for dev in self.devices}
        for path in sorted(paths - existing):
            if self._paths and path not in self._paths:
                continue
            dev = ev.open_device(path)
            if not dev:
                continue
            if not (set(self.abs_codes) & dev.abs or set(self.key_codes) & dev.keys):
                dev.close()
                continue
            self.devices.append(dev)
            if self._resumed:
                self._sync_keys(dev, block=True)
                self._block_axes(dev)
            if self.verbose:
                print(f"[trigger] Watching {dev.path} {dev.name!r}", flush=True)

    def __enter__(self):
        self._discover()
        self._next_discovery = time.monotonic() + 1.0
        return self

    def __exit__(self, *exc) -> None:
        for dev in self.devices:
            dev.close()
        self.devices.clear()


    def _norm(self, dev: ev.Device, code: int, raw: int) -> float:
        lo, hi = dev.abs_ranges.get(code, (0, 255))
        span = (hi - lo) or 1
        return max(0.0, min(1.0, (raw - lo) / span))

    def prepare(self, now):
        if now >= self._next_discovery:
            self._discover()
            for dev in self.devices:
                if dev.path in self._snapshot_retry:
                    self._sync_keys(dev, block=True)
            self._next_discovery = now + 1.0

    def fds(self):
        return [dev.fd for dev in self.devices]

    def deadline(self):
        deadlines = []
        deadlines.append(self._next_discovery)
        if self._below_since is not None:
            deadlines.append(self._below_since + self.release_grace)
        return min(deadlines, default=None)

    def process(self, ready, now):
        for dev in list(self.devices):
            if dev.fd not in ready:
                continue
            try:
                events = dev.read()
            except OSError:
                self._remove(dev)
                self._next_discovery = 0.0
                continue
            for etype, code, value in events:
                if etype == ev.EV_SYN and code == ev.SYN_DROPPED:
                    self._dropped.add(dev.path)
                    continue
                if dev.path in self._dropped:
                    if etype == ev.EV_SYN and code == ev.SYN_REPORT:
                        self._dropped.discard(dev.path)
                        self._sync_keys(dev)
                    continue
                if etype == ev.EV_KEY and code in self.key_codes:
                    key = (dev.path, code)
                    if value == 1 and key not in self._blocked:
                        self._key_down.add(key)
                    elif value == 0:
                        self._key_down.discard(key)
                        self._blocked.discard(key)

    def _sync_keys(self, dev, block=False):
        self._key_down = {key for key in self._key_down if key[0] != dev.path}
        try:
            down = {(dev.path, code) for code in dev.key_snapshot(self.key_codes)}
        except OSError:
            self._blocked.update((dev.path, code) for code in self.key_codes)
            self._snapshot_retry.add(dev.path)
            return
        if dev.path in self._snapshot_retry:
            self._blocked = {key for key in self._blocked if key[0] != dev.path}
            self._snapshot_retry.discard(dev.path)
        if block:
            self._blocked.update(down)
        else:
            self._key_down.update(down - self._blocked)

    def _block_axes(self, dev):
        for code in self.abs_codes:
            if code in dev.abs:
                raw, _lo, _hi, _fuzz = ev.abs_info(dev.fd, code)
                if self._norm(dev, code, raw) > self.release_threshold:
                    self._axes_blocked.add((dev.path, code))

    def suspend(self):
        self._resumed = True
        self._key_down.clear()
        self._blocked.clear()
        self._dropped.clear()
        self._snapshot_retry.clear()
        self._axes_blocked.clear()
        for dev in list(self.devices):
            try:
                for _ in range(32):
                    if not dev.read():
                        break
                self._sync_keys(dev, block=True)
                self._block_axes(dev)
            except OSError:
                self._remove(dev)
        self.pressed = False
        self.value = 0.0
        self._below_since = None
        self._next_discovery = 0.0

    def advance(self, now):
        best = 0.0
        for dev in self.devices:
            for code in self.abs_codes:
                if code in dev.abs:
                    val, _lo, _hi, _fuzz = ev.abs_info(dev.fd, code)
                    normalized = self._norm(dev, code, val)
                    key = (dev.path, code)
                    if key in self._axes_blocked:
                        if normalized <= self.release_threshold:
                            self._axes_blocked.discard(key)
                        continue
                    best = max(best, normalized)
        self.value = max(best, 1.0 if self._key_down else 0.0)
        if not self.pressed:
            if self.value >= self.press_threshold:
                self.pressed = True
                self._below_since = None
        elif self.value <= self.release_threshold:
            if self._below_since is None:
                self._below_since = now
            elif now >= self._below_since + self.release_grace:
                self.pressed = False
                self._below_since = None
        else:
            self._below_since = None

    def poll(self, timeout=0.1):
        from .sources import poll_sources
        return poll_sources([self], timeout)
