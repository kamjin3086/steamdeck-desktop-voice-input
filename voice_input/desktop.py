"""Native desktop window owning a single recognition subprocess."""
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import tempfile

from PySide6.QtCore import QProcess, QTimer, Qt
from PySide6.QtGui import QAction, QIcon, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
                              QMenu, QMessageBox, QPlainTextEdit, QScrollArea, QSystemTrayIcon,
                              QVBoxLayout, QWidget)

from . import decky_install, models_registry as registry
from .desktop_style import WORKSPACE_STYLE
from .ui_controls import CommandButton
from .model_dialog import ModelDialog
from .bind import binding_label, configured_triggers, with_triggers
from .binding_capture import BindingCapture
from .hidraw import load_config, save_config
from .runtime import ROOT, desktop_command, socket_path


class BindingDialog(QDialog):
    def __init__(self, parent=None, *, add=False):
        super().__init__(parent)
        self.add = add
        self.setWindowTitle('Add voice activation button' if add
                            else 'Change voice activation buttons')
        self.setWindowModality(Qt.WindowModal)
        self.setMinimumWidth(440)
        self.candidate = None
        self.capture = None
        self.listening = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)
        self.current = QLabel('Current buttons: ' + binding_label(
            configured_triggers(load_config())))
        layout.addWidget(self.current)
        self.message = QLabel('Pausing recognition; please wait...')
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.detected = QLabel('New button: waiting for input')
        layout.addWidget(self.detected)
        self.buttons = QDialogButtonBox()
        self.confirm = CommandButton('Confirm')
        self.buttons.addButton(self.confirm, QDialogButtonBox.AcceptRole)
        self.cancel = CommandButton('Cancel')
        self.buttons.addButton(self.cancel, QDialogButtonBox.RejectRole)
        for button in (self.confirm, self.cancel):
            button.setMinimumHeight(38)
            button.setAutoDefault(False)
            button.setFocusPolicy(Qt.NoFocus)
        self.confirm.setEnabled(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.poll)

    def listen(self):
        if self.listening or self.candidate is not None:
            return
        self.listening = True
        try:
            self.capture = BindingCapture(keyboard_only=True) if self.add else BindingCapture()
        except Exception as exc:
            self.message.setText(f'Cannot listen for buttons: {exc}')
            return
        if self.add:
            self.message.setText('Press the keyboard key to add. Click Confirm to save, or Cancel to keep the current bindings.')
        else:
            self.message.setText('Press the keyboard or controller button to bind. Hold a rear button for about half a second, then release.\nClick Confirm to save, or Cancel to keep the current bindings.')
        self.timer.start()

    def poll(self):
        try:
            candidate = self.capture.poll()
        except Exception as exc:
            self.stop_capture()
            self.message.setText(f'Input capture failed: {exc}. Cancel and try again.')
            return
        if candidate is not None:
            self.candidate = candidate
            self.stop_capture()
            self.detected.setText('New button: ' + binding_label(candidate))
            self.message.setText('Button detected. Click Confirm to save or Cancel to keep the current binding.')
            self.confirm.setEnabled(True)
            self.confirm.setFocusPolicy(Qt.StrongFocus)
            self.cancel.setFocusPolicy(Qt.StrongFocus)

    def stop_capture(self):
        self.timer.stop()
        if self.capture:
            self.capture.close()
            self.capture = None

    def accept(self):
        if self.candidate is None:
            return
        try:
            cfg = load_config(strict=True)
            triggers = configured_triggers(cfg)
            if self.add:
                if self.candidate in triggers:
                    self.message.setText('That trigger is already configured. Cancel and choose a different key.')
                    return
                triggers.append(dict(self.candidate))
            else:
                triggers = [dict(self.candidate)]
            save_config(with_triggers(cfg, triggers))
        except Exception as exc:
            self.message.setText(f'Save failed: {exc}. Retry or cancel this change.')
            return
        super().accept()

    def done(self, result):
        self.stop_capture()
        super().done(result)

    def keyPressEvent(self, event):
        # Physical keys, including Enter/Escape, are candidates; only explicit
        # button clicks/window close should confirm or cancel this operation.
        event.accept()


class Window(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.exiting = False
        self.setWindowTitle('Voice Input')
        self.setWindowIcon(QIcon(str(ROOT / 'packaging/voice-input.svg')))
        self.resize(588, 448)
        shell = QWidget()
        shell.setObjectName('voiceWorkspace')
        shell.setStyleSheet(WORKSPACE_STYLE)
        self.setCentralWidget(shell)
        shell_layout = QVBoxLayout(shell)
        shell_layout.setSpacing(0)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        scroll = self.scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        shell_layout.addWidget(scroll, 1)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 24, 24, 12)
        layout.setSpacing(12)

        header = QVBoxLayout()
        header.setSpacing(4)
        self.status = QLabel('Starting…')
        font = self.status.font()
        font.setPointSize(21)
        font.setBold(True)
        self.status.setFont(font)
        self.status.setWordWrap(True)
        header.addWidget(self.status)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        header.addWidget(self.hint)
        self.refresh_binding()
        layout.addLayout(header)
        layout.addSpacing(8)

        draft_heading = QHBoxLayout()
        draft_label = QLabel('Draft')
        draft_font = draft_label.font()
        draft_font.setBold(True)
        draft_label.setFont(draft_font)
        draft_heading.addWidget(draft_label, 1)
        self.clear_draft_button = CommandButton('Clear')
        self.clear_draft_button.setAccessibleName('Clear draft')
        self.clear_draft_button.setMinimumSize(74, 40)
        self.clear_draft_button.setToolTip('Clear the draft (Ctrl+Z undoes it)')
        self.clear_draft_button.setEnabled(False)
        draft_heading.addWidget(self.clear_draft_button)
        self.copy_draft_button = CommandButton('Copy')
        self.copy_draft_button.setObjectName('copyDraft')
        self.copy_draft_button.setAccessibleName('Copy draft')
        self.copy_draft_button.setMinimumSize(84, 40)
        self.copy_draft_button.setToolTip('Copy the entire draft (Ctrl+Shift+C)')
        self.copy_draft_button.setEnabled(False)
        draft_heading.addWidget(self.copy_draft_button)
        layout.addLayout(draft_heading)
        self.draft = QPlainTextEdit()
        self.draft.setAccessibleName('Draft')
        self.draft.setPlaceholderText('Click here to try dictation or type a draft.')
        self.draft.setTabChangesFocus(True)
        self.draft.setMinimumHeight(144)
        draft_label.setBuddy(self.draft)
        layout.addWidget(self.draft, 1)
        self.draft.textChanged.connect(self.draft_changed)
        self.copy_draft_button.clicked.connect(self.copy_draft)
        self.clear_draft_button.clicked.connect(self.clear_draft)
        self.copy_shortcut = QShortcut(QKeySequence('Ctrl+Shift+C'), self.draft)
        self.copy_shortcut.setContext(Qt.WidgetShortcut)
        self.copy_shortcut.activated.connect(self.copy_draft)

        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setFrameShadow(QFrame.Plain)
        divider.setStyleSheet('color: palette(mid);')
        shell_layout.addWidget(divider)
        footer = QHBoxLayout()
        footer.setContentsMargins(24, 12, 24, 20)
        footer.setSpacing(8)
        self.settings_button = CommandButton('Settings')
        self.activity_button = CommandButton('Activity log')
        self.exit_button = CommandButton('Quit application')
        for button in (self.settings_button, self.activity_button):
            button.setCheckable(True)
            button.setMinimumHeight(40)
            footer.addWidget(button)
        footer.addStretch(1)
        self.exit_button.setMinimumHeight(40)
        self.exit_button.clicked.connect(self.shutdown)
        footer.addWidget(self.exit_button)
        shell_layout.addLayout(footer)

        self.settings = QWidget()
        details = QVBoxLayout(self.settings)
        details.setContentsMargins(0, 8, 0, 0)
        details.setSpacing(8)
        self.model = QLabel()
        self.model.setWordWrap(True)
        details.addWidget(self.model)
        self.refresh_model()
        self.model_button = CommandButton('Change model / languages')
        self.model_button.clicked.connect(self.change_model)
        self.bind_button = CommandButton('Rebind button')
        self.add_bind_button = CommandButton('Add keyboard key…')
        self.start_button = CommandButton('Start recognition')
        self.stop_button = CommandButton('Stop recognition')
        for buttons in ((self.model_button, self.bind_button), (self.start_button, self.stop_button)):
            row = QHBoxLayout()
            row.setSpacing(8)
            for button in buttons:
                button.setMinimumHeight(40)
                row.addWidget(button, 1)
            details.addLayout(row)
        self.add_bind_button.setMinimumHeight(40)
        details.addWidget(self.add_bind_button)
        details.addSpacing(8)
        self.decky_button = CommandButton('Install Decky plugin…')
        self.decky_button.setMinimumHeight(40)
        self.decky_button.clicked.connect(self.install_decky_plugin)
        details.addWidget(self.decky_button)
        self.decky_status = QLabel('Optional: adds Voice Input to Game Mode.')
        self.decky_status.setTextFormat(Qt.PlainText)
        self.decky_status.setWordWrap(True)
        details.addWidget(self.decky_status)
        self.decky_process = QProcess(self)
        self.decky_process.setWorkingDirectory(str(ROOT))
        self.decky_process.finished.connect(self.decky_install_finished)
        self.decky_process.errorOccurred.connect(self.decky_install_error)
        self.decky_result_dir = None
        self.settings.hide()
        self.settings_button.toggled.connect(self.toggle_settings)
        layout.addWidget(self.settings)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setAccessibleName('Activity log')
        self.log.setPlaceholderText('Startup details, transcripts, and errors appear here.')
        self.log.document().setMaximumBlockCount(500)
        self.log.setFixedHeight(120)
        self.log.hide()
        self.activity_button.toggled.connect(self.toggle_activity)
        layout.addWidget(self.log)
        self.detail_target = None
        self.detail_timer = QTimer(self)
        self.detail_timer.setSingleShot(True)
        self.detail_timer.timeout.connect(self.scroll_to_details)
        self.worker = QProcess(self)
        self.worker.setWorkingDirectory(str(ROOT))
        params = QProcess.UnixProcessParameters()
        params.flags = QProcess.UnixProcessFlag.CreateNewSession
        self.worker.setUnixProcessParameters(params)
        self.stop_requested = False
        self.worker.started.connect(self.worker_started)
        self.worker.setProcessChannelMode(QProcess.MergedChannels)
        self.worker.readyReadStandardOutput.connect(self.read_output)
        self.worker.finished.connect(self.finished)
        self.worker.errorOccurred.connect(self.process_error)
        self.start_button.clicked.connect(self.start)
        self.stop_button.clicked.connect(self.stop)
        self.bind_button.clicked.connect(self.bind)
        self.add_bind_button.clicked.connect(lambda _checked=False: self.bind(add=True))
        self.binding_dialog = None
        self.model_dialog = None
        self.resume_after_model = False
        self.resume_after_binding = False
        self.restart_after_stop = False
        self.pending = b''
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            self.tray.setToolTip('Voice Input')
            menu = QMenu(self)
            show_action = QAction('Open Voice Input', self)
            show_action.triggered.connect(self.reveal)
            menu.addAction(show_action)
            quit_action = QAction('Quit application', self)
            quit_action.triggered.connect(self.shutdown)
            menu.addAction(quit_action)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda _reason: self.reveal())
            self.tray.show()
        QTimer.singleShot(0, self.start)

    def toggle_settings(self, shown):
        self.show_details(self.settings, shown)

    def toggle_activity(self, shown):
        self.show_details(self.log, shown)

    def show_details(self, panel, shown):
        panel.setVisible(shown)
        if shown:
            # The panel's geometry is updated on the next layout pass.
            self.detail_target = panel
            self.detail_timer.start(0)

    def scroll_to_details(self):
        panel, self.detail_target = self.detail_target, None
        if panel is not None and panel.isVisible():
            self.scroll.ensureWidgetVisible(panel, 0, 12)

    def install_decky_plugin(self):
        if self.decky_result_dir is not None:
            return
        try:
            plan = decky_install.plan_install()
        except (OSError, RuntimeError) as exc:
            self.decky_status.setText(str(exc))
            return
        terminal = shutil.which('konsole')
        if plan.needs_terminal and not terminal:
            self.decky_status.setText('Administrator approval needs Konsole. Open a terminal in this folder and run bash init.sh --with-decky ./deck-voice-input.zip.')
            return
        message = ('Add Deck Voice Input to your existing Decky Loader?\n\n'
                   'This reuses the X-ASR model or downloads it if missing. Your desktop model and button binding stay unchanged.')
        if plan.loader_scope:
            message += '\n\nDecky Loader will restart so it can pick up the plugin. Other Decky plugins may briefly reload.'
        if terminal:
            message += '\n\nKonsole will show progress and asks for your Deck password only if Decky needs it.'
        if QMessageBox.question(self, 'Install Decky plugin', message,
                                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes:
            return
        self.decky_result_dir = tempfile.TemporaryDirectory(prefix='voice-decky-result-')
        result = Path(self.decky_result_dir.name) / 'result.json'
        command = [sys.executable, '-u', '-m', 'voice_input.decky_install', '--result', str(result)]
        if terminal:
            command = [terminal, '--nofork', '-e', *command]
        self.decky_status.setText('Installing plugin… Check the terminal if it asks for approval.')
        self.decky_button.setEnabled(False)
        self.decky_process.start(command[0], command[1:])

    def decky_install_error(self, error):
        if error == QProcess.FailedToStart:
            self.decky_install_finished()

    def decky_install_finished(self, *_):
        directory = self.decky_result_dir
        if directory is None:
            return
        self.decky_result_dir = None
        try:
            result = json.loads((Path(directory.name) / 'result.json').read_text(encoding='utf-8'))
            self.decky_status.setText(result['message'])
            if result['installed']:
                self.decky_button.setText('Reinstall Decky plugin…')
        except (OSError, ValueError, KeyError):
            self.decky_status.setText('Installation did not finish. If the terminal was closed or approval denied, try again.')
        finally:
            directory.cleanup()
            self.decky_button.setEnabled(True)
        if self.exiting:
            self.maybe_quit()

    def draft_changed(self):
        has_text = bool(self.draft.toPlainText().strip())
        self.copy_draft_button.setText('Copy')
        self.copy_draft_button.setEnabled(has_text)
        self.clear_draft_button.setEnabled(has_text)

    def clear_draft(self):
        if self.draft.toPlainText():
            self.draft.clear()
            self.draft.setFocus()

    def copy_draft(self):
        text = self.draft.toPlainText()
        if text.strip():
            self.app.clipboard().setText(text)
            self.copy_draft_button.setText('Copied')

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def launch(self, args):
        self.stop_requested = False
        self.pending = b''
        self.start_button.setEnabled(False)
        self.bind_button.setEnabled(True)
        self.stop_button.setEnabled(True)
        self.worker.start(sys.executable, ['-u', '-m', 'voice_input.main', *args])

    def start(self):
        if self.worker.state() != QProcess.NotRunning:
            return
        if self.binding_dialog is not None or self.model_dialog is not None:
            return
        self.restart_after_stop = False
        self.refresh_binding()
        cfg = load_config()
        self.refresh_model()
        self.status.setText('Loading model...')
        self.launch(['run'])

    def refresh_binding(self):
        label = binding_label(configured_triggers(load_config()))
        self.hint.setText(f'Hold {label} to speak. Release all triggers to finish.')

    def bind(self, *, add=False):
        if self.model_dialog is not None:
            self.model_dialog.raise_()
            return
        if self.binding_dialog is not None:
            self.binding_dialog.raise_()
            return
        self.restart_after_stop = False
        self.resume_after_binding = self.worker.state() != QProcess.NotRunning
        dialog = BindingDialog(self, add=add)
        self.binding_dialog = dialog
        dialog.finished.connect(self.binding_done)
        dialog.open()
        if self.resume_after_binding:
            self.stop()
        else:
            dialog.listen()

    def binding_done(self, result):
        dialog = self.binding_dialog
        self.binding_dialog = None
        self.refresh_binding()
        if result == QDialog.Accepted:
            action = 'Activation button added: ' if dialog.add else 'Activation buttons replaced: '
            self.log.appendPlainText(action + binding_label(configured_triggers(load_config())))
        else:
            self.log.appendPlainText('Binding change canceled; the previous triggers are unchanged.')
        dialog.deleteLater()
        if self.resume_after_binding and not self.exiting:
            if self.worker.state() == QProcess.NotRunning:
                self.start()
            else:
                self.restart_after_stop = True
        self.resume_after_binding = False

    def refresh_model(self):
        cfg = load_config().get('asr', {})
        name = cfg.get('model', registry.DEFAULT_MODEL)
        if cfg.get('backend', 'local') == 'local' and name in registry.models():
            spec = registry.get(name)
            self.model.setText(f"Speech languages: {spec['name']}\nEngine: {spec.get('engine', spec['name'])}")
        else:
            self.model.setText(f"Speech service: {cfg.get('backend')} / {name}")

    def change_model(self):
        if self.binding_dialog is not None:
            self.binding_dialog.raise_()
            return
        if self.model_dialog is not None:
            self.model_dialog.raise_()
            return
        self.restart_after_stop = False
        self.resume_after_model = self.worker.state() != QProcess.NotRunning
        self.model_dialog = ModelDialog(self)
        self.model_dialog.finished.connect(self.model_done)
        self.model_dialog.open()
        if self.resume_after_model:
            self.stop()
        else:
            self.model_dialog.allow_switch()

    def model_done(self, result):
        dialog = self.model_dialog
        self.model_dialog = None
        self.refresh_model()
        self.log.appendPlainText('Speech model selected.' if result == QDialog.Accepted else 'Model change canceled; previous selection kept.')
        dialog.deleteLater()
        if self.exiting:
            self.maybe_quit()
        elif self.resume_after_model:
            if self.worker.state() == QProcess.NotRunning:
                self.start()
            else:
                self.restart_after_stop = True
        self.resume_after_model = False

    def worker_started(self):
        if self.stop_requested or self.exiting:
            self.stop()

    def stop(self):
        if self.worker.state() != QProcess.NotRunning:
            self.stop_requested = True
            self.status.setText('Stopping...')
            self.stop_button.setEnabled(False)
            pid = int(self.worker.processId())
            self.worker.terminate()
            QTimer.singleShot(2500, lambda pid=pid: self.force_stop_worker(pid))

    def force_stop_worker(self, pid):
        if pid <= 0 or self.worker.state() == QProcess.NotRunning or int(self.worker.processId()) != pid:
            return
        # Native decoding may defer SIGTERM. The Qt worker owns a new session;
        # kill its group so pw-record cannot survive a forced desktop shutdown.
        try:
            if os.getpgid(pid) == pid:
                os.killpg(pid, signal.SIGKILL)
            else:
                self.worker.kill()
        except ProcessLookupError:
            pass

    def process_error(self, error):
        self.log.appendPlainText(f'Process error: {self.worker.errorString()}')
        if error == QProcess.FailedToStart:
            self.finished(1, QProcess.CrashExit)

    def read_output(self):
        self.pending += bytes(self.worker.readAllStandardOutput())
        while b'\n' in self.pending:
            line, self.pending = self.pending.split(b'\n', 1)
            text = line.decode('utf-8', errors='replace')
            self.log.appendPlainText(text)
            if '== Ready' in text:
                self.status.setText('Ready to dictate')
            elif text.startswith('●'):
                self.status.setText('Listening…')
            elif text.startswith('○') and 'continue listening' not in text:
                self.status.setText('Ready to dictate')

    def finished(self, code, _status):
        self.read_output()
        if self.pending:
            self.log.appendPlainText(self.pending.decode('utf-8', errors='replace'))
            self.pending = b''
        self.start_button.setEnabled(True)
        self.bind_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.status.setText('Recognition stopped' if code == 0 else 'Recognition unavailable')
        if code and not self.stop_requested and not self.exiting:
            self.activity_button.setChecked(True)
        if self.exiting:
            self.maybe_quit()
        elif self.model_dialog is not None:
            self.model_dialog.allow_switch()
        elif self.binding_dialog is not None:
            self.binding_dialog.listen()
        elif self.restart_after_stop:
            self.restart_after_stop = False
            self.start()

    def maybe_quit(self):
        preparing = self.model_dialog is not None and self.model_dialog.process.state() != QProcess.NotRunning
        if self.exiting and self.worker.state() == QProcess.NotRunning and not preparing and self.decky_result_dir is None:
            self.app.quit()

    def shutdown(self):
        self.exiting = True
        if self.binding_dialog is not None:
            self.binding_dialog.reject()
        if self.model_dialog is not None:
            self.model_dialog.reject()
        self.stop()
        self.maybe_quit()

    def closeEvent(self, event):
        # Accept the desktop's close request, including session/logout shutdown.
        self.shutdown()
        event.accept()


def main():
    # Hold a lock while checking/removing stale sockets and starting the server.
    # Concurrent desktop launches cannot delete each other's live endpoint.
    import fcntl
    from .runtime import state_dir
    if '--check' in sys.argv:
        app = QApplication(['voice-input-check'])
        print(f'Qt available: {QGuiApplication.platformName()}')
        return 0
    with (state_dir() / 'desktop.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if desktop_command('show'):
            return 0
        app = QApplication(sys.argv)
        app.setApplicationName('voice-input')
        app.setQuitOnLastWindowClosed(False)
        QGuiApplication.setDesktopFileName('voice-input')
        server = QLocalServer()
        QLocalServer.removeServer(socket_path())
        if not server.listen(socket_path()):
            raise RuntimeError(server.errorString())
    window = Window(app)
    app.commitDataRequest.connect(lambda _manager: window.shutdown())
    connections = set()

    def connected():
        while server.hasPendingConnections():
            client = server.nextPendingConnection()
            connections.add(client)
            buffer = bytearray()

            def receive(client=client, buffer=buffer):
                buffer.extend(bytes(client.readAll()))
                if b'\n' not in buffer:
                    return
                command = bytes(buffer).split(b'\n', 1)[0]
                client.write(b'OK\n')
                client.flush()
                client.disconnectFromServer()
                if command == b'stop':
                    window.shutdown()
                else:
                    window.reveal()

            client.readyRead.connect(receive)
            client.disconnected.connect(lambda client=client: (connections.discard(client), client.deleteLater()))
            if client.bytesAvailable():
                receive()
    server.newConnection.connect(connected)
    signal.signal(signal.SIGTERM, lambda *_: window.shutdown())
    signal.signal(signal.SIGINT, lambda *_: window.shutdown())
    tick = QTimer()
    tick.timeout.connect(lambda: None)
    tick.start(250)
    window.show()
    result = app.exec()
    server.close()
    return result


if __name__ == '__main__':
    raise SystemExit(main())
