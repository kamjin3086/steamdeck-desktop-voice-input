"""Timing and state regressions for individual and combined trigger sources."""
import errno
import unittest
from unittest.mock import patch
from voice_input.sources import AnyTriggerSource, make_source

class Clock:
    def __init__(self):
        self.now = 0.0
        self.index = 0
        self.pending = []
    def monotonic(self):
        return self.now
    def select(self, fds, _write, _error, timeout):
        end = self.now + timeout
        if self.pending:
            return ([7] if 7 in fds else [], [], [])
        if 7 in fds and self.index < 100 and self.index * .005 <= end:
            self.now = max(self.now, self.index * .005)
            self._enqueue()
            return [7], [], []
        self.now = end
        self._enqueue()
        return ([7] if self.pending and 7 in fds else [], [], [])
    def _enqueue(self):
        while self.index < 100 and self.index * .005 <= self.now + 1e-9:
            report = bytearray(64)
            report[0] = 1
            if 20 <= self.index < 70:
                report[9] = 0x80
            self.pending.append(bytes(report))
            self.index += 1
    def read(self, fd, size):
        self._enqueue()
        if not self.pending:
            raise BlockingIOError(errno.EAGAIN, 'empty')
        return self.pending.pop(0)

class Reader:
    def __init__(self):
        self.fds = {7: '/dev/fake'}
    def __exit__(self, *args):
        self.fds.clear()

class TriggerSourcesTest(unittest.TestCase):
    def test_report_timing_for_dict_single_and_multiple(self):
        hid = {'source': 'hidraw', 'report_id': 1, 'byte': 9, 'bit': 7}
        key = {'source': 'evdev-key', 'code': 100}
        for config in (hid, [hid], [hid, key]):
            with self.subTest(config=config):
                clock = Clock()
                with patch('voice_input.hidraw.HidrawReader', Reader), \
                     patch('voice_input.hidraw.os.read', side_effect=clock.read), \
                     patch('voice_input.sources.select.select', side_effect=clock.select), \
                     patch('time.monotonic', side_effect=clock.monotonic), \
                     patch('voice_input.trigger.ev.list_devices', return_value=[]):
                    with make_source(config) as source:
                        events = []
                        for _ in range(1000):
                            events.extend((edge, clock.now) for edge in source.poll(.02))
                            if clock.now > .55:
                                break
                        else:
                            self.fail('poll loop did not advance')
                self.assertEqual([edge for edge, _ in events], ['press', 'release'])
                self.assertTrue(.129 <= events[0][1] <= .150, events)
                self.assertTrue(.379 <= events[1][1] <= .400, events)
                self.assertEqual(clock.pending, [])

class CombinedStateTest(unittest.TestCase):
    class Source:
        def __init__(self):
            self.pressed = False
            self.value = 0
            self.next_state = False
        def prepare(self, now): pass
        def fds(self): return []
        def deadline(self): return None
        def process(self, ready, now): pass
        def advance(self, now):
            self.pressed = self.next_state
            self.value = float(self.pressed)
        def suspend(self):
            self.pressed = self.next_state = False
            self.value = 0

    def test_cross_source_handoff_and_release(self):
        combined = AnyTriggerSource([{'source':'evdev-key','code':100}],.3,.12)
        first, second = self.Source(), self.Source()
        combined.sources = [first, second]
        with patch('voice_input.sources.select.select', return_value=([],[],[])):
            first.next_state=True
            self.assertEqual(combined.poll(0),['press'])
            first.next_state=False; second.next_state=True
            self.assertEqual(combined.poll(0),[])
            self.assertEqual(combined.value,1.0)
            second.next_state=False
            self.assertEqual(combined.poll(0),['release'])

    def test_resume_ends_active_hold_once(self):
        combined = AnyTriggerSource([{'source':'evdev-key','code':100}],.3,.12)
        source = self.Source(); combined.sources=[source]
        with patch('voice_input.sources.select.select', return_value=([],[],[])), \
             patch('voice_input.sources.time.clock_gettime', side_effect=[1,2,2]), \
             patch('voice_input.sources.time.monotonic', return_value=0):
            source.next_state=True
            self.assertEqual(combined.poll(0),['press'])
            self.assertEqual(combined.poll(0),['release'])
            self.assertEqual(combined.poll(0),[])

if __name__ == '__main__':
    unittest.main()
