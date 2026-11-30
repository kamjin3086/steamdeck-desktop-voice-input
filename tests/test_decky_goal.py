"""The opt-in Game Mode install: detection, approval plan, and explicit result messages."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from voice_input import decky_install
from voice_input import models_registry


class DeckyInstallPlanTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.plugins = self.root / 'homebrew/plugins'
        self.plugins.mkdir(parents=True)
        self.checkout = self.root / 'checkout'
        self.checkout.mkdir()
        (self.checkout / 'deck-voice-input.zip').write_bytes(b'zip')

    def tearDown(self):
        self.temp.cleanup()

    def test_no_decky_directory_means_no_hidden_installation(self):
        with patch.object(decky_install.Path, 'home', return_value=self.root):
            (self.plugins / 'x').unlink(missing_ok=True)
            self.plugins.rmdir()
            with self.assertRaisesRegex(RuntimeError, 'Decky Loader was not found'):
                decky_install.plan_install(self.checkout)

    def test_missing_plugin_zip_is_reported_instead_of_installing_nothing(self):
        with patch.object(decky_install.Path, 'home', return_value=self.root):
            (self.checkout / 'deck-voice-input.zip').unlink()
            with self.assertRaisesRegex(RuntimeError, 'plugin ZIP is missing'):
                decky_install.plan_install(self.checkout)

    def test_approval_plan_detects_loader_scope_and_privilege_need(self):
        with patch.object(decky_install.Path, 'home', return_value=self.root), \
                patch.object(decky_install, 'active_loader_scope', return_value='system'):
            plan = decky_install.plan_install(self.checkout)
        self.assertEqual(plan.plugins_dir, self.plugins.resolve())
        self.assertEqual(plan.loader_scope, 'system')
        self.assertTrue(plan.needs_terminal)

    def test_only_active_user_owned_loader_needs_no_terminal(self):
        with patch.object(decky_install.Path, 'home', return_value=self.root), \
                patch.object(decky_install, 'active_loader_scope', return_value='user'), \
                patch.object(decky_install.os, 'access', return_value=True):
            plan = decky_install.plan_install(self.checkout)
        self.assertFalse(plan.needs_terminal)

    def test_install_orders_model_check_then_restart_and_reports_both(self):
        plan = decky_install.InstallPlan(self.checkout / 'deck-voice-input.zip', self.plugins, 'user')
        calls = []
        with patch.object(models_registry, 'install',
                          side_effect=lambda *a, **k: calls.append('model')) as install, \
                patch.object(decky_install, 'install_decky', side_effect=lambda *a: calls.append('files')), \
                patch.object(decky_install, 'reload_loader', side_effect=lambda scope: calls.append('reload') or 'done'):
            self.assertEqual(decky_install.install_game_mode(plan), 'done')
        self.assertEqual(calls, ['model', 'files', 'reload'])
        install.assert_called_once()

    def test_restart_failure_is_visible_not_claimed_as_listed(self):
        with patch.object(decky_install.subprocess, 'run', side_effect=OSError('no bus')):
            message = decky_install.reload_loader('user')
        self.assertIn('could not be restarted', message)
        self.assertIn('Restart your Deck', message)

    def test_cli_writes_failure_result_for_a_missing_plugin(self):
        result = self.root / 'result.json'
        self.plugins.rmdir()
        with patch.object(decky_install.Path, 'home', return_value=self.root):
            self.assertEqual(decky_install.main(['--result', str(result)]), 1)
        payload = json.loads(result.read_text())
        self.assertFalse(payload['installed'])
        self.assertIn('Decky Loader was not found', payload['message'])
