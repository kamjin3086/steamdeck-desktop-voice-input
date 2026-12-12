"""Keyboard disconnect, hotplug, snapshots, and shared-key state."""
import errno
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from voice_input import evdevraw as ev
from voice_input.trigger import TriggerWatcher
from voice_input.sources import AnyTriggerSource

class Device:
    def __init__(self, path, fd):
        self.path, self.fd, self.name = path, fd, 'Keyboard'
        self.keys, self.abs = {100, 101, 102}, set()
        self.closed = False
        self.events = []
        self.down = set()
    def read(self):
        result = self.events.pop(0) if self.events else []
        if isinstance(result, Exception):
            raise result
        return result
    def key_snapshot(self, codes):
        return set(codes) & self.down
    def close(self):
        self.closed = True

IDENTITY = SimpleNamespace(st_dev=1, st_ino=2, st_rdev=3)

class ReconnectTest(unittest.TestCase):
    def test_disconnect_and_reconnect(self):
        old, new = Device('/dev/input/event1', 10), Device('/dev/input/event1', 11)
        old.events = [[(ev.EV_KEY,100,1)], OSError(errno.ENODEV, 'gone')]
        new.events = [[], [(ev.EV_KEY,100,1)]]
        with patch('voice_input.trigger.ev.device_paths', return_value=[old.path]), \
             patch('voice_input.trigger.ev.open_device', side_effect=[old,new]), \
             patch('voice_input.trigger.os.stat', return_value=IDENTITY), \
             patch('voice_input.trigger.os.fstat', return_value=IDENTITY), \
             patch('voice_input.sources.select.select', side_effect=lambda r,w,x,t: (r, [], [])), \
             patch('time.monotonic', side_effect=[0,0,0,0,0,0,0,0,0,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1]):
            with TriggerWatcher(abs_codes=(), key_codes=(100,), release_grace=0) as watcher:
                self.assertEqual(watcher.poll(0), ['press'])
                self.assertEqual(watcher.poll(0), [])
                self.assertEqual(watcher.poll(0), ['release'])
                self.assertEqual(watcher.poll(0), ['press'])
        self.assertTrue(old.closed)
        self.assertTrue(new.closed)

    def test_three_keys_share_one_watcher(self):
        source = AnyTriggerSource([{'source':'evdev-key','code':n} for n in (100,101,102)],.3,.12)
        self.assertEqual(len(source.sources), 1)
        self.assertEqual(source.sources[0].key_codes, (100,101,102))

    def test_two_keyboards_independent_holds(self):
        a,b=Device('a',1),Device('b',2)
        a.events=[[(ev.EV_KEY,100,1)],[(ev.EV_KEY,100,0)]]
        b.events=[[(ev.EV_KEY,100,1)]]
        w=TriggerWatcher(abs_codes=(),key_codes=(100,),release_grace=0)
        w.devices=[a,b]
        w.process([1,2],0); w.advance(0)
        self.assertTrue(w.pressed)
        w.process([1],1); w.advance(1)
        self.assertTrue(w.pressed)

    def test_suspend_blocks_key_until_release(self):
        d=Device('a',1); d.down={100}
        w=TriggerWatcher(abs_codes=(),key_codes=(100,)); w.devices=[d]
        w.suspend()
        d.events=[[(ev.EV_KEY,100,1)]]; w.process([1],0); w.advance(0)
        self.assertFalse(w.pressed)
        d.events=[[(ev.EV_KEY,100,0),(ev.EV_KEY,100,1)]]; w.process([1],1); w.advance(1)
        self.assertTrue(w.pressed)

    def test_dropped_events_resync_only_configured_keys(self):
        d=Device('a',1); d.down={100}
        w=TriggerWatcher(abs_codes=(),key_codes=(100,)); w.devices=[d]
        d.events=[[(ev.EV_SYN,ev.SYN_DROPPED,0),(ev.EV_KEY,100,0),
                   (ev.EV_SYN,ev.SYN_REPORT,0)]]
        w.process([1],0); w.advance(0)
        self.assertTrue(w.pressed)
        self.assertEqual(w._key_down,{('a',100)})

    def test_snapshot_failure_blocks_untrusted_key(self):
        d=Device('a',1)
        d.key_snapshot=lambda codes: (_ for _ in ()).throw(OSError('unavailable'))
        w=TriggerWatcher(abs_codes=(),key_codes=(100,)); w.devices=[d]
        w.suspend()
        d.events=[[(ev.EV_KEY,100,1)]]
        w.process([1],0); w.advance(0)
        self.assertFalse(w.pressed)

    def test_read_eof_and_transient_no_data(self):
        d=ev.Device.__new__(ev.Device); d.fd=10; d.path='fake'
        with patch('voice_input.evdevraw.os.read', side_effect=BlockingIOError()):
            self.assertEqual(d.read(),[])
        with patch('voice_input.evdevraw.os.read', return_value=b''):
            with self.assertRaises(OSError) as error: d.read()
            self.assertEqual(error.exception.errno,errno.ENODEV)

    def test_incremental_discovery_does_not_reopen_live_device(self):
        d=Device('/dev/input/event1',10)
        w=TriggerWatcher(abs_codes=(),key_codes=(100,))
        with patch('voice_input.trigger.ev.device_paths',return_value=[d.path]), \
             patch('voice_input.trigger.ev.open_device',return_value=d) as opened, \
             patch('voice_input.trigger.os.stat',return_value=IDENTITY), \
             patch('voice_input.trigger.os.fstat',return_value=IDENTITY):
            w._discover()
            for _ in range(60): w._discover()
        opened.assert_called_once_with(d.path)
        self.assertFalse(d.closed)

    def test_axis_held_during_resume_requires_release(self):
        d=Device('a',1); d.abs={ev.ABS_Z}; d.abs_ranges={ev.ABS_Z:(0,255)}
        w=TriggerWatcher(abs_codes=(ev.ABS_Z,),key_codes=()); w.devices=[d]
        with patch('voice_input.trigger.ev.abs_info',return_value=(255,0,255,0)):
            w.suspend(); w.advance(0)
            self.assertFalse(w.pressed)
        with patch('voice_input.trigger.ev.abs_info',return_value=(0,0,255,0)):
            w.advance(1)
        with patch('voice_input.trigger.ev.abs_info',return_value=(255,0,255,0)):
            w.advance(2)
            self.assertTrue(w.pressed)

    def test_failed_resume_snapshot_is_retried(self):
        d=Device('a',1)
        with patch.object(d, 'key_snapshot', side_effect=[OSError('unavailable'), set()]):
            w=TriggerWatcher(abs_codes=(),key_codes=(100,)); w.devices=[d]
            w.suspend()
            with patch.object(w, '_discover'):
                w.prepare(1)
            d.events=[[(ev.EV_KEY,100,1)]]
            w.process([1],2); w.advance(2)
            self.assertTrue(w.pressed)

if __name__ == '__main__': unittest.main()
