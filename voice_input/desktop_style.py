"""Quiet rounded controls using the current Qt light or dark palette."""

WORKSPACE_STYLE = """
QWidget#voiceWorkspace QPushButton {
    background: palette(button);
    color: palette(button-text);
    border: 1px solid palette(mid);
    border-radius: 10px;
    padding: 0 12px;
}
QWidget#voiceWorkspace QPushButton:enabled:hover {
    border-color: palette(highlight);
}
QWidget#voiceWorkspace QPushButton:enabled:pressed {
    background: palette(midlight);
    border-color: palette(highlight);
}
QWidget#voiceWorkspace QPushButton:enabled:checked {
    background: palette(midlight);
    color: palette(button-text);
    border-color: palette(highlight);
}
QWidget#voiceWorkspace QPushButton#copyDraft:enabled {
    font-weight: 600;
    background: palette(highlight);
    color: palette(highlighted-text);
    border-color: palette(highlight);
}
QWidget#voiceWorkspace QPushButton#copyDraft:enabled:hover {
    border-color: palette(highlighted-text);
}
QWidget#voiceWorkspace QPushButton:disabled {
    color: palette(placeholder-text);
    border-color: palette(midlight);
}
QWidget#voiceWorkspace QPlainTextEdit {
    background: palette(base);
    color: palette(text);
    border: 1px solid palette(mid);
    border-radius: 12px;
    padding: 10px;
}
QWidget#voiceWorkspace QPlainTextEdit:focus {
    border-color: palette(highlight);
}
"""
