"""Install a locally supplied Decky ZIP into an existing Decky Loader installation."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from .runtime import ROOT

PLUGIN = "Deck Voice Input"
PLUGIN_FOLDER = "deck-voice-input"
LOADER_SERVICE = "plugin_loader.service"
FILES = ("main.py", "package.json", "LICENSE", "DECKY-API-LICENSE.txt", "dist/index.js", "plugin.json")


def default_plugins_dir():
    return Path.home() / "homebrew/plugins"


def bundled_archive(checkout=ROOT):
    return next((p for p in (checkout / "deck-voice-input.zip", checkout / ".release/deck-voice-input.zip")
                 if p.is_file()), None)


def active_loader_scope():
    for scope, flags in (("user", ["--user"]), ("system", [])):
        try:
            if subprocess.run(["systemctl", *flags, "is-active", "--quiet", LOADER_SERVICE],
                              timeout=3, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                return scope
        except (OSError, subprocess.TimeoutExpired):
            return None
    return None


def closest_existing_directory(path):
    return next(item for item in (path, *path.parents) if item.exists())


@dataclass(frozen=True)
class InstallPlan:
    archive: Path
    plugins_dir: Path
    loader_scope: str | None

    @property
    def needs_terminal(self):
        dest = self.plugins_dir / PLUGIN_FOLDER
        return self.loader_scope == "system" or any(
            not os.access(closest_existing_directory((dest / file).parent), os.W_OK) for file in FILES)


def plan_install(checkout=ROOT):
    plugins = default_plugins_dir()
    if not plugins.is_dir():
        raise RuntimeError("Decky Loader was not found in ~/homebrew. Install Decky Loader first; for a custom directory, use the CLI installer.")
    archive = bundled_archive(checkout)
    if archive is None:
        raise RuntimeError("The plugin ZIP is missing. Download the application test bundle, not GitHub's Source code archive.")
    return InstallPlan(archive, plugins.resolve(), active_loader_scope())


def install_decky(archive, plugins_dir=None, config_dir=None, checkout=ROOT):
    if os.getuid() == 0:
        raise RuntimeError("Run the installer as the Deck user; only copying into Decky's folder may use sudo.")
    plugins_dir = Path(plugins_dir or default_plugins_dir()).expanduser()
    if not plugins_dir.is_dir():
        raise RuntimeError("Decky's plugins folder is missing. Install Decky Loader or pass --decky-plugins-dir.")
    plugins_dir = plugins_dir.resolve()
    dest = plugins_dir / PLUGIN_FOLDER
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
        for file in FILES:  # Publish the manifest last so the loader won't see an incomplete fresh plugin.
            writable = closest_existing_directory((dest / file).parent)
            prefix = [] if os.access(writable, os.W_OK) else ["sudo", "--"]
            subprocess.run([*prefix, "install", "-D", "-m", "0644", "--", str(Path(stage) / file), str(dest / file)], check=True)
        config_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=config_dir, delete=False) as pointer:
            pointer.write(str(Path(checkout).resolve()) + "\n")
        os.replace(pointer.name, config_dir / "decky-checkout")
    print(f"Decky plugin files installed: {dest}")


def reload_loader(scope):
    if scope is None:
        return "Plugin installed. Decky Loader was not active; restart your Deck before checking the Game Mode list."
    command = ["systemctl", "--user"] if scope == "user" else ["sudo", "--", "systemctl"]
    try:
        subprocess.run([*command, "restart", LOADER_SERVICE], check=True, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return "Plugin installed, but Decky Loader could not be restarted. Restart your Deck, then check the Game Mode list."
    return "Plugin installed and Decky Loader restarted. Open Decky in Game Mode to use it."


def install_game_mode(plan):
    from . import models_registry as registry

    print("Checking the shared X-ASR model…", flush=True)
    last = [0.0]

    def progress(done, total):
        if total and (done == total or done - last[0] >= 4 * 1024 * 1024):
            last[0] = done
            print(f"\rModel download: {done * 100 // total}%", end="", flush=True)

    registry.install("xasr", on_phase=lambda phase: print(f"\nModel: {phase}", flush=True), on_progress=progress)
    print(flush=True)
    install_decky(plan.archive, plan.plugins_dir)
    return reload_loader(plan.loader_scope)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result", required=True, type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        message = install_game_mode(plan_install())
        result = {"installed": True, "message": message}
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        result = {"installed": False, "message": f"Plugin installation failed: {exc}"}
    args.result.write_text(json.dumps(result), encoding="utf-8")
    print(result["message"], flush=True)
    return 0 if result["installed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
