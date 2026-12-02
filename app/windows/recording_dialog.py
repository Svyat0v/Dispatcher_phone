from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QSlider,
    QMessageBox
)


class RecordingDialog(QDialog):

    def __init__(self, recording_path, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Запись разговора")
        self.resize(500, 220)

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)

        self.player.setAudioOutput(self.audio_output)

        self.audio_output.setVolume(0.8)

        layout = QVBoxLayout(self)

        self.file_label = QLabel(
            Path(recording_path).name
        )

        self.time_label = QLabel("00:00 / 00:00")

        # Ползунок воспроизведения
        self.position_slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.position_slider.setRange(0, 0)

        # Кнопки управления
        buttons_layout = QHBoxLayout()

        self.play_button = QPushButton("Воспроизвести")
        self.pause_button = QPushButton("Пауза")
        self.stop_button = QPushButton("Стоп")

        buttons_layout.addWidget(self.play_button)
        buttons_layout.addWidget(self.pause_button)
        buttons_layout.addWidget(self.stop_button)

        # Регулировка громкости
        self.volume_slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(80)

        layout.addWidget(self.file_label)
        layout.addWidget(self.position_slider)
        layout.addWidget(self.time_label)
        layout.addLayout(buttons_layout)
        layout.addWidget(QLabel("Громкость"))
        layout.addWidget(self.volume_slider)

        # Подключение сигналов
        self.play_button.clicked.connect(
            self.player.play
        )

        self.pause_button.clicked.connect(
            self.player.pause
        )

        self.stop_button.clicked.connect(
            self.player.stop
        )

        self.player.positionChanged.connect(
            self.update_position
        )

        self.player.durationChanged.connect(
            self.update_duration
        )

        self.position_slider.sliderMoved.connect(
            self.player.setPosition
        )

        self.volume_slider.valueChanged.connect(
            self.update_volume
        )

        self.player.errorOccurred.connect(
            self.on_error
        )

        # Загружаем аудиофайл
        self.player.setSource(
            QUrl.fromLocalFile(
                str(Path(recording_path).resolve())
            )
        )

    def update_position(self, position):

        if not self.position_slider.isSliderDown():
            self.position_slider.setValue(position)

        current = self.format_time(position)

        duration = self.format_time(
            self.player.duration()
        )

        self.time_label.setText(
            f"{current} / {duration}"
        )

    def update_duration(self, duration):

        self.position_slider.setRange(0, duration)

        self.update_position(self.player.position())

    def update_volume(self, value):

        self.audio_output.setVolume(value / 100)

    @staticmethod
    def format_time(milliseconds):

        seconds = milliseconds // 1000

        minutes, seconds = divmod(seconds, 60)

        return f"{minutes:02}:{seconds:02}"

    def on_error(self, error, message):

        QMessageBox.warning(
            self,
            "Ошибка воспроизведения",
            message
        )

    def done(self, result):

        self.player.stop()

        super().done(result)
