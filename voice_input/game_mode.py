"""Game Mode dictation worker: JSON lines over Decky's child-process pipes, no sockets."""

from __future__ import annotations

import json
import queue
import sys
import threading
import time

from .audio_stream import AudioStream, SAMPLE_RATE
from .backends import create_backend
from .backends.base import Backend, Session
from .backends.local_sherpa import parse_hotwords
from .hidraw import load_config

MAX_SECONDS = 30
MAX_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS
MAX_TEXT = 4096


def settings():
    asr = load_config().get("asr", {})
    hotwords = asr.get("hotwords", "")
    return hotwords if isinstance(hotwords, str) else ""


def new_backend(hotwords):
    return create_backend(dict(backend="local", model="xasr", num_threads=1,
                               hotwords=hotwords, endpoint=True))


class GameDictation:
    """A single recording at a time; only a finished, unconsumed result can be sent."""

    def __init__(self, backend_factory=new_backend, audio_factory=AudioStream,
                 read_hotwords=settings, clock=time.monotonic):
        self.backend_factory = backend_factory
        self.audio_factory = audio_factory
        self.read_hotwords = read_hotwords
        self.clock = clock
        self.backend: Backend | None = None
        self.hotwords: str | None = None
        self.audio: AudioStream | None = None
        self.session: Session | None = None
        self.phase = "idle"
        self.text = ""
        self.error = ""
        self.generation = 0
        self.cursor = 0
        self.last_audio_at = 0.0
        self.started_at = 0.0

    def status(self):
        return dict(phase=self.phase, text=self.text, error=self.error, generation=self.generation)

    def _prepare(self) -> Backend:
        raw_hotwords = self.read_hotwords()
        hotwords = parse_hotwords(raw_hotwords)
        if self.backend is None or self.hotwords != hotwords:
            self.backend = self.backend_factory(raw_hotwords)
            self.hotwords = hotwords
        assert self.backend is not None
        return self.backend

    def start(self):
        if self.phase == "listening":
            return
        self.cancel()
        self.generation += 1
        self.session = self._prepare().open_session(on_partial=self._partial)
        audio = self.audio = self.audio_factory(preroll=0, max_seconds=MAX_SECONDS + 1)
        audio.start()
        self.cursor = 0
        self.started_at = self.last_audio_at = self.clock()
        self.phase = "listening"

    def _partial(self, text):
        self.text = text[:MAX_TEXT]

    def _accept_pending(self, audio: AudioStream, session: Session):
        data, _ = audio.read_since(self.cursor)
        remaining = MAX_BYTES - self.cursor
        count = min(len(data) // 2 * 2, remaining)
        if count:
            session.accept(data[:count])
            self.cursor += count
            self.last_audio_at = self.clock()

    def tick(self):
        if self.phase != "listening":
            return
        audio, session = self.audio, self.session
        assert audio is not None and session is not None
        self._accept_pending(audio, session)
        now = self.clock()
        if now - self.last_audio_at >= 3 and self.cursor < MAX_BYTES:
            raise RuntimeError("No audio received. Check the active PipeWire microphone.")
        if self.cursor >= MAX_BYTES or now - self.started_at >= MAX_SECONDS or session.at_endpoint():
            self.finish()

    def finish(self):
        if self.phase != "listening":
            return
        audio, session = self.audio, self.session
        assert audio is not None and session is not None
        # Take the final available chunk before stopping capture, with no microphone active during native flush.
        try:
            self._accept_pending(audio, session)
        finally:
            self.audio = None
            audio.stop()
        self.session = None
        result = session.finish().strip()[:MAX_TEXT] if self.cursor else ""
        self.text = result
        self.phase = "ready" if result else "empty"

    def cancel(self):
        audio, self.audio = self.audio, None
        session, self.session = self.session, None
        try:
            if audio is not None:
                audio.stop()
        finally:
            if session is not None:
                session.cancel()
        self.phase = "idle"
        self.text = self.error = ""

    def take(self, generation):
        if self.phase != "ready" or generation != self.generation:
            return ""
        text = self.text
        self.cancel()
        return text

    def dispatch(self, message):
        action = message.get("action")
        if action == "take":
            return self.take(message.get("generation"))
        if action == "prepare":
            if self.phase != "listening":
                self._prepare()
                if self.phase == "error":
                    self.cancel()
        elif action == "start":
            self.start()
        elif action == "finish":
            self.finish()
        elif action == "cancel":
            self.cancel()
        elif action != "status":
            raise ValueError("Unknown game dictation command")
        return self.status()

    def fail(self, exc):
        try:
            self.cancel()
        finally:
            self.phase = "error"
            self.error = str(exc)[:500]


def main():
    commands = queue.Queue(maxsize=4)

    def read_commands():
        for line in sys.stdin:
            if len(line) > 4096:
                break
            commands.put(line)
        commands.put(None)

    threading.Thread(target=read_commands, daemon=True).start()
    worker = GameDictation()
    try:
        while True:
            try:
                line = commands.get(timeout=0.04 if worker.phase == "listening" else None)
            except queue.Empty:
                try:
                    worker.tick()
                except Exception as exc:
                    worker.fail(exc)
                continue
            if line is None:
                break
            try:
                outcome = worker.dispatch(json.loads(line))
                reply = dict(ok=True, value=outcome)
            except Exception as exc:
                worker.fail(exc)
                reply = dict(ok=False, error=worker.error)
            print(json.dumps(reply), flush=True)
            if worker.phase == "listening":
                try:
                    worker.tick()
                except Exception as exc:
                    worker.fail(exc)
    except BrokenPipeError:
        pass
    finally:
        worker.cancel()


if __name__ == "__main__":
    main()
