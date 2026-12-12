"""Replay synthetic HID reports through a pipe; no hardware or audio is used."""
import argparse
import os
import statistics
import threading
import time
from unittest.mock import patch
from voice_input.sources import make_source

HID = {'source': 'hidraw', 'report_id': 1, 'byte': 9, 'bit': 7}
KEY = {'source': 'evdev-key', 'code': 100}

def run(rate, mode, cycles):
    read_fd, write_fd = os.pipe()
    os.set_blocking(read_fd, False)
    stamps = []
    class Reader:
        def __init__(self): self.fds = {read_fd: 'pipe'}
        def __exit__(self, *args):
            for fd in list(self.fds): os.close(fd)
            self.fds.clear()
    config = HID if mode == 'single' else [HID] if mode == 'list' else [HID, KEY]
    def write():
        start = time.monotonic() + .05
        try:
            for i in range(cycles * 40):
                time.sleep(max(0, start + i / rate - time.monotonic()))
                data = bytearray(64); data[0] = 1
                if 10 <= i % 40 < 30: data[9] = 128
                now = time.monotonic()
                os.write(write_fd, data)
                if i % 40 in (10, 30): stamps.append(now)
            time.sleep(.1)
        finally:
            os.close(write_fd)
    with patch('voice_input.hidraw.HidrawReader', Reader), \
         patch('voice_input.hidraw.find_deck_hidraws', return_value=[]), \
         patch('voice_input.trigger.ev.device_paths', return_value=[]):
        writer = threading.Thread(target=write); writer.start()
        events = []
        with make_source(config) as source:
            end = time.monotonic() + cycles * 40 / rate + 2
            while time.monotonic() < end and len(events) < cycles * 2:
                events.extend((edge, time.monotonic()) for edge in source.poll(.02))
            writer.join()

    latency = [(at - stamp) * 1000 for (_, at), stamp in zip(events, stamps)]
    expected = ['press', 'release'] * cycles
    errors = len(events) != len(expected) or [e for e, _ in events] != expected
    if latency:
        p95 = sorted(latency)[int((len(latency)-1)*.95)]
        print(f'{rate}Hz {mode}: events={len(events)}/{len(expected)} median={statistics.median(latency):.1f}ms p95={p95:.1f}ms max={max(latency):.1f}ms errors={errors}')
    else:
        print(f'{rate}Hz {mode}: no events')
    return not errors

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--cycles',type=int,default=30)
    args = parser.parse_args()
    results = [run(rate, mode, args.cycles) for rate in (200,500) for mode in ('single','list','mixed')]
    raise SystemExit(0 if all(results) else 1)
