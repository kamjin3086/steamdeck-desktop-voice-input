"""Regression checks for hardware-button focus and desktop shutdown."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt, QProcess
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from voice_input import desktop


class DesktopRegressionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_mapped_space_does_not_reopen_binding_dialog(self):
        with patch.object(desktop.Window, 'start'), patch.object(desktop.Window, 'bind') as bind:
            window = desktop.Window(self.app)
            window.show()
            self.app.processEvents()
            # Steam Input may send Space after mouse interaction with a button.
            window.bind_button.setFocus()
            QTest.keyClick(window.bind_button, Qt.Key_Space)
            self.assertEqual(bind.call_count, 0)
            window.exiting = True
            window.close()

    def test_editable_draft_copies_full_unicode_text_not_the_log_or_selection(self):
        with patch.object(desktop.Window, 'start'):
            window = desktop.Window(self.app)
            window.show()
            self.app.processEvents()
            self.assertFalse(window.copy_draft_button.isEnabled())
            window.log.setPlainText('Not part of the draft')
            window.draft.setFocus()
            QTest.keyClicks(window.draft, 'Deck test')
            window.draft.appendPlainText('\u4f60\u597d')
            expected = 'Deck test\n\u4f60\u597d'
            window.draft.selectAll()
            cursor = window.draft.textCursor()
            cursor.setPosition(0)
            cursor.setPosition(4, cursor.MoveMode.KeepAnchor)
            window.draft.setTextCursor(cursor)
            self.assertTrue(window.clear_draft_button.isEnabled())
            QTest.mouseClick(window.copy_draft_button, Qt.LeftButton)
            self.assertEqual(self.app.clipboard().text(), expected)
            self.assertEqual(window.draft.toPlainText(), expected)
            self.assertEqual(window.copy_draft_button.text(), 'Copied')
            QTest.mouseClick(window.clear_draft_button, Qt.LeftButton)
            self.assertEqual(window.draft.toPlainText(), '')
            self.assertFalse(window.copy_draft_button.isEnabled())
            self.assertFalse(window.clear_draft_button.isEnabled())
            self.assertEqual(window.copy_draft_button.text(), 'Copy')
            self.assertEqual(self.app.clipboard().text(), expected)
            window.draft.setPlainText('Scratch that')
            self.assertTrue(window.clear_draft_button.isEnabled())
            QTest.mouseClick(window.clear_draft_button, Qt.LeftButton)
            self.assertEqual(window.draft.toPlainText(), '')
            window.exiting = True
            window.close()

    def test_draft_stays_visible_when_secondary_panels_are_opened_or_closed(self):
        with patch.object(desktop.Window, 'start'):
            window = desktop.Window(self.app)
            window.resize(440, 380)
            window.show()
            self.app.processEvents()
            self.assertTrue(window.draft.isVisible())
            self.assertFalse(window.settings.isVisible())
            self.assertFalse(window.log.isVisible())
            window.draft.setPlainText('Keep this draft')
            QTest.mouseClick(window.settings_button, Qt.LeftButton)
            QTest.mouseClick(window.activity_button, Qt.LeftButton)
            self.app.processEvents()
            self.assertTrue(window.model_button.isVisible())
            self.assertTrue(window.log.isVisible())
            self.assertEqual(window.scroll.horizontalScrollBar().maximum(), 0)
            self.assertGreater(window.scroll.verticalScrollBar().maximum(), 0)
            self.assertLessEqual(window.activity_button.geometry().bottom(), window.height())
            QTest.mouseClick(window.settings_button, Qt.LeftButton)
            QTest.mouseClick(window.activity_button, Qt.LeftButton)
            self.assertFalse(window.settings.isVisible())
            self.assertFalse(window.log.isVisible())
            self.assertEqual(window.draft.toPlainText(), 'Keep this draft')
            window.exiting = True
            window.close()

    def test_unexpected_worker_exit_reveals_activity_log(self):
        with patch.object(desktop.Window, 'start'):
            window = desktop.Window(self.app)
            window.show()
            self.app.processEvents()
            window.finished(1, QProcess.CrashExit)
            self.assertTrue(window.activity_button.isChecked())
            self.assertTrue(window.log.isVisible())
            self.assertEqual(window.status.text(), 'Recognition unavailable')
            window.exiting = True
            window.close()

    def test_decky_card_is_opt_in_and_explains_missing_loader(self):
        with patch.object(desktop.Window, 'start'):
            window = desktop.Window(self.app)
            self.assertIn('Optional', window.decky_status.text())
            with patch.object(desktop.decky_install, 'plan_install', side_effect=RuntimeError('Decky Loader was not found')):
                QTest.mouseClick(window.decky_button, Qt.LeftButton)
            self.assertIn('Decky Loader was not found', window.decky_status.text())
            self.assertEqual(window.decky_process.state(), QProcess.NotRunning)
            window.exiting = True
            window.close()

    def test_decky_install_requires_confirmation_and_shows_result(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp, patch.object(desktop.Window, 'start'):
            archive = Path(temp) / 'deck-voice-input.zip'
            archive.write_bytes(b'zip')
            plan = desktop.decky_install.InstallPlan(archive, Path(temp), None)
            window = desktop.Window(self.app)
            with patch.object(desktop.decky_install, 'plan_install', return_value=plan), \
                    patch.object(desktop.QMessageBox, 'question', return_value=desktop.QMessageBox.Cancel) as question:
                QTest.mouseClick(window.decky_button, Qt.LeftButton)
            self.assertEqual(question.call_count, 1)
            self.assertEqual(window.decky_process.state(), QProcess.NotRunning)
            self.assertIn('Optional', window.decky_status.text())

            window.decky_result_dir = tempfile.TemporaryDirectory(prefix='voice-decky-test-')
            Path(window.decky_result_dir.name, 'result.json').write_text(
                '{"installed": true, "message": "Plugin installed and Decky Loader restarted."}')
            window.decky_install_finished()
            self.assertEqual(window.decky_status.text(), 'Plugin installed and Decky Loader restarted.')
            self.assertEqual(window.decky_button.text(), 'Reinstall Decky plugin…')
            self.assertIsNone(window.decky_result_dir)
            window.exiting = True
            window.close()

    def test_window_close_exits_instead_of_minimizing(self):
        with patch.object(desktop.Window, 'start'):
            window = desktop.Window(self.app)
            window.show()
            self.app.processEvents()
            window.close()
            self.assertTrue(window.exiting)
            self.assertFalse(window.isVisible())

    def test_close_forces_a_stuck_decoder_and_its_child_to_exit(self):
        import sys
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as temp, patch.object(desktop.Window, 'start'):
            window = desktop.Window(self.app)
            window.show()
            self.app.processEvents()
            pidfile = str(Path(temp) / 'child.pid')
            code = ("import signal, subprocess, sys, time; "
                    "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                    "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
                    "open(sys.argv[1],'w').write(str(child.pid)); time.sleep(60)")
            window.worker.start(sys.executable, ['-c', code, pidfile])
            try:
                self.assertTrue(window.worker.waitForStarted(2000))
                for _ in range(40):
                    if Path(pidfile).exists(): break
                    QTest.qWait(25)
                child = int(Path(pidfile).read_text())
                self.assertEqual(os.getpgid(window.worker.processId()), window.worker.processId())
                window.close()
                QTest.qWait(2800)
                self.assertEqual(window.worker.state(), QProcess.NotRunning)
                stat = Path(f'/proc/{child}/stat')
                self.assertTrue(not stat.exists() or stat.read_text().split()[2] == 'Z')
            finally:
                if window.worker.state() != QProcess.NotRunning:
                    os.killpg(window.worker.processId(), 9)
                    window.worker.waitForFinished(2000)



if __name__ == '__main__':
    unittest.main()
