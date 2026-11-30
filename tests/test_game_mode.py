"""Exercise the Game Mode transaction with a deterministic capture source."""

import unittest

from voice_input.game_mode import GameDictation


class Audio:
    def __init__(self, **_):
        self.data = b""
        self.stops = 0

    def start(self):
        pass

    def read_since(self, offset):
        return self.data[offset:], len(self.data)

    def stop(self):
        self.stops += 1


class Session:
    def __init__(self, on_partial):
        self.on_partial = on_partial
        self.accepted = b""
        self.endpoint = False
        self.cancelled = False

    def accept(self, data):
        self.accepted += data
        self.on_partial("\u4f60\u597d Steam")

    def at_endpoint(self):
        return self.endpoint

    def finish(self):
        return "\u4f60\u597d Steam Deck"

    def cancel(self):
        self.cancelled = True


class GameDictationTest(unittest.TestCase):
    def setUp(self):
        self.loads = []
        self.now = 0.0
        self.hotwords = ""
        self.worker = GameDictation(self.backend_factory, Audio, lambda: self.hotwords, lambda: self.now)

    def backend_factory(self, config):
        self.loads.append(config)
        return self

    def open_session(self, on_partial):
        return Session(on_partial)

    def test_preview_is_not_sendable_and_final_is_consumed_exactly_once(self):
        w = self.worker
        w.dispatch({"action": "prepare"})
        w.start()
        capture = w.audio
        capture.data = b"abc"
        w.tick()
        self.assertEqual(w.session.accepted, b"ab")
        self.assertEqual(w.status()["text"], "\u4f60\u597d Steam")
        self.assertEqual(w.take(w.generation), "")
        capture.data += b"d"
        session = w.session
        session.endpoint = True
        w.tick()
        self.assertEqual(session.accepted, b"abcd")
        self.assertEqual(capture.stops, 1)
        self.assertEqual(w.take(w.generation - 1), "")
        self.assertEqual(w.take(w.generation), "\u4f60\u597d Steam Deck")
        self.assertEqual(w.take(w.generation), "")
        self.assertEqual(len(self.loads), 1)

    def test_cancel_drops_audio_and_stale_generation(self):
        w = self.worker
        w.start()
        session, capture, old = w.session, w.audio, w.generation
        w.cancel()
        self.assertEqual(capture.stops, 1)
        self.assertTrue(session.cancelled)
        self.assertEqual(w.status()["text"], "")
        w.start()
        w.audio.data = b"ab"
        w.finish()
        self.assertEqual(w.take(old), "")
        self.assertEqual(len(self.loads), 1)

    def test_changed_hotwords_reload_and_no_audio_times_out(self):
        w = self.worker
        w.start()
        w.cancel()
        self.hotwords = "Steam Deck"
        w.start()
        capture = w.audio
        self.now = 3
        with self.assertRaises(RuntimeError) as error:
            w.tick()
        w.fail(error.exception)
        self.assertEqual(capture.stops, 1)
        self.assertEqual(w.status()["phase"], "error")
        self.assertEqual(self.loads, ["", "Steam Deck"])

    def test_no_pcm_means_no_final(self):
        self.worker.start()
        self.worker.finish()
        self.assertEqual(self.worker.status()["phase"], "empty")
        self.assertEqual(self.worker.take(self.worker.generation), "")
