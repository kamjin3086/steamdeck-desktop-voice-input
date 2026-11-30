import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from voice_input.decky_install import FILES, install_decky


class DeckyInstallationTest(unittest.TestCase):
    def test_install_only_expected_unprivileged_files_and_save_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            plugins = directory / "plugins"
            plugins.mkdir()
            archive = directory / "bundle.zip"
            config = directory / "config"
            with zipfile.ZipFile(archive, 'w') as bundle:
                for file in FILES:
                    data = json.dumps(dict(name="Deck Voice Input", flags=[], api_version=1)) if file == "plugin.json" else "sample"
                    bundle.writestr(f"deck-voice-input/{file}", data)
            install_decky(archive, plugins, config, directory)
            install_decky(archive, plugins, config, directory)
            self.assertEqual((config / "decky-checkout").read_text(), f"{directory}\n")
            self.assertEqual((plugins / "deck-voice-input/dist/index.js").read_text(), "sample")

    def test_reject_unexpected_path_without_writing_any_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            plugins = directory / "plugins"
            plugins.mkdir()
            archive = directory / "bundle.zip"
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr("deck-voice-input/../outside", "unexpected")
            with self.assertRaisesRegex(RuntimeError, "Unexpected Decky ZIP layout"):
                install_decky(archive, plugins, directory / "config", directory)
            self.assertFalse(list(plugins.iterdir()))
