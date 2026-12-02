import sys

from PySide6.QtWidgets import QApplication, QFileDialog

from app.windows.recording_dialog import RecordingDialog


app = QApplication(sys.argv)

filename, _ = QFileDialog.getOpenFileName(
    None,
    "Выберите аудиофайл",
    "",
    "Audio (*.wav *.mp3)"
)

if filename:

    dialog = RecordingDialog(filename)

    dialog.exec()