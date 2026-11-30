"""Install a locally supplied Decky ZIP into an existing Decky Loader installation."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from .runtime import ROOT

PLUGIN = "Deck Voice Input"
FILES = ("main.py", "package.json", "LICENSE", "DECKY-API-LICENSE.txt", "dist/index.js", "plugin.json")


def install_decky(archive, plugins_dir=None, config_dir=None, checkout=ROOT):
    if os.getuid() == 0:
        raise RuntimeError("Run the installer as the Deck user; only copying into Decky's folder may use sudo.")
    plugins_dir = Path(plugins_dir or Path.home() / "homebrew/plugins").expanduser()
    if not plugins_dir.is_dir():
        raise RuntimeError("Decky's plugins folder is missing. Install Decky Loader or pass --decky-plugins-dir.")
    plugins_dir = plugins_dir.resolve()
    dest = plugins_dir / "deck-voice-input"
    if dest.is_symlink() or (dest / "dist").is_symlink() or any((dest / f).is_symlink() for f in FILES):
        raise RuntimeError("Refusing a symlink in the Decky plugin destination.")
    config_dir = Path(config_dir or Path.home() / ".config/voice-input")
    with tempfile.TemporaryDirectory(prefix="voice-decky-") as stage, zipfile.ZipFile(archive) as bundle:
        members = [item.filename for item in bundle.infolist() if not item.is_dir()]
        root = "deck-voice-input/"
        if sorted(members) != sorted(root + f for f in FILES):
            raise RuntimeError("Unexpected Decky ZIP layout; use the ZIP built by scripts/build-decky.sh.")
        if any(bundle.getinfo(root + f).file_size > 4 * 1024 * 1024 for f in FILES):
            raise RuntimeError("The Decky ZIP unexpectedly contains a large file.")
        manifest = json.loads(bundle.read(root + "plugin.json"))
        if manifest.get("name") != PLUGIN or manifest.get("flags") != [] or manifest.get("api_version") != 1:
            raise RuntimeError("Unexpected or privileged Decky plugin manifest.")
        for file in FILES:
            target = Path(stage) / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(root + file))
        config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config_dir, delete=False) as pointer:
            pointer.write(str(Path(checkout).resolve()) + "\n")
        os.replace(pointer.name, config_dir / "decky-checkout")
        for file in FILES:  # Publish the manifest last so the loader won't see an incomplete fresh plugin.
            parent = (dest / file).parent
            writable = parent if parent.exists() else dest if dest.exists() else plugins_dir
            prefix = [] if os.access(writable, os.W_OK) else ["sudo", "--"]
            subprocess.run([*prefix, "install", "-D", "-m", "0644", "--", str(Path(stage) / file), str(dest / file)], check=True)
    print(f"Decky plugin: {dest}. Return to Game Mode; restart Steam if the plugin is not listed.")
