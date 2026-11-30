"""Unprivileged Decky adapter. Run the model in the Desktop installation's Python venv."""

import asyncio
import json
import os
from pathlib import Path


class Plugin:
    def __init__(self):
        self.child: asyncio.subprocess.Process | None = None
        self.lock = asyncio.Lock()
        self.closed = False

    async def _spawn(self):
        if os.getuid() == 0:
            raise RuntimeError("Voice Input must run as the signed-in Deck user, not root.")
        home = Path(os.environ.get("DECKY_USER_HOME", Path.home()))
        pointer = home / ".config/voice-input/decky-checkout"
        try:
            root = Path(pointer.read_text(encoding="utf-8").strip())
        except OSError:
            raise RuntimeError("Run the Desktop install with --with-decky first.") from None
        python = root / ".venv/bin/python"
        if not root.is_absolute() or not python.is_file() or not (root / "voice_input/game_mode.py").is_file():
            raise RuntimeError("Desktop installation not found. Run the installer again.")
        runtime = Path(f"/run/user/{os.getuid()}")
        if not runtime.is_dir():
            raise RuntimeError("The signed-in user's audio session is unavailable.")
        env = dict(os.environ, HOME=str(home), XDG_RUNTIME_DIR=str(runtime))
        for key in ("PYTHONHOME", "PYTHONPATH", "PIPEWIRE_REMOTE", "PIPEWIRE_RUNTIME_DIR"):
            env.pop(key, None)
        # Decky's frozen loader may preload private libraries incompatible with the system Python.
        if "LD_LIBRARY_PATH_ORIG" in env:
            env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
        else:
            env.pop("LD_LIBRARY_PATH", None)
        self.child = await asyncio.create_subprocess_exec(
            str(python), "-u", "-m", "voice_input.game_mode", cwd=root, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
        )

    async def _stop(self):
        child, self.child = self.child, None
        if child is None:
            return
        if child.stdin is not None:
            child.stdin.close()  # Let the worker close its microphone on EOF.
        try:
            await asyncio.wait_for(child.wait(), timeout=4)
        except asyncio.TimeoutError:
            # The child owns a process group including pw-record. Only kill that group.
            import signal
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await child.wait()

    async def _request(self, action, *, generation=None, spawn=True):
        async with self.lock:
            if self.closed:
                return {"ok": False, "error": "Voice Input is unloading."}
            try:
                if self.child is None or self.child.returncode is not None:
                    if not spawn:
                        return {"ok": True, "value": None}
                    await self._spawn()
                child = self.child
                assert child is not None and child.stdin is not None and child.stdout is not None
                payload = dict(action=action, generation=generation)
                child.stdin.write((json.dumps(payload) + "\n").encode())
                await child.stdin.drain()
                line = await asyncio.wait_for(child.stdout.readline(), timeout=25)
                if not line:
                    raise RuntimeError("The speech worker stopped. Check the installed model and try again.")
                return json.loads(line)
            except (OSError, RuntimeError, ValueError, asyncio.TimeoutError) as exc:
                await self._stop()
                return {"ok": False, "error": str(exc) or "The speech worker timed out."}

    async def prepare(self):
        return await self._request("prepare")

    async def start(self):
        return await self._request("start")

    async def status(self):
        return await self._request("status")

    async def finish(self):
        return await self._request("finish")

    async def cancel(self):
        return await self._request("cancel", spawn=False)

    async def take(self, generation: int):
        return await self._request("take", generation=generation, spawn=False)

    async def _unload(self):
        async with self.lock:
            self.closed = True
            await self._stop()
