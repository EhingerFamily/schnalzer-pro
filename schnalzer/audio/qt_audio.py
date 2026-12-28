"""Abspielen und Aufnehmen über Qt Multimedia (Windows: WASAPI, keine Zusatzinstallation)."""

from __future__ import annotations

import time

import numpy as np
from PySide6 import QtCore, QtMultimedia

from .pcm import from_pcm, stretch_events, to_pcm

_FMT = {
    QtMultimedia.QAudioFormat.Int16: "int16",
    QtMultimedia.QAudioFormat.Int32: "int32",
    QtMultimedia.QAudioFormat.UInt8: "uint8",
    QtMultimedia.QAudioFormat.Float: "float",
}


def _choose_format(device, rate: int) -> QtMultimedia.QAudioFormat:
    fmt = QtMultimedia.QAudioFormat()
    fmt.setSampleRate(rate)
    fmt.setChannelCount(1)
    fmt.setSampleFormat(QtMultimedia.QAudioFormat.Int16)
    if device.isFormatSupported(fmt):
        return fmt
    return device.preferredFormat()


class Player(QtCore.QObject):
    """Spielt einen Ausschnitt ab, wahlweise verlangsamt. Meldet die Position in Originalzeit."""

    positionChanged = QtCore.Signal(float)
    playingChanged = QtCore.Signal(bool)
    finished = QtCore.Signal()  # bis zum Ende gespielt, nicht von Hand gestoppt

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sink: QtMultimedia.QAudioSink | None = None
        self._buffer: QtCore.QBuffer | None = None
        self._data = QtCore.QByteArray()
        self._start_s = 0.0
        self._end_s = 0.0
        self._speed = 1.0
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)
        self._t_started = 0.0
        self._duration_s = 0.0

    @staticmethod
    def available() -> bool:
        return bool(QtMultimedia.QMediaDevices.audioOutputs())

    def is_playing(self) -> bool:
        return self._sink is not None

    def play(self, x: np.ndarray, sr: int, start_s: float, end_s: float, speed: float, onsets: list[float]) -> bool:
        self.stop()
        device = QtMultimedia.QMediaDevices.defaultAudioOutput()
        if device.isNull():
            return False
        y = stretch_events(x, sr, onsets, speed, start_s, end_s)
        fmt = _choose_format(device, sr)
        pcm = to_pcm(y, sr, fmt.sampleRate(), fmt.channelCount(), _FMT.get(fmt.sampleFormat(), "float"))
        self._data = QtCore.QByteArray(pcm)
        self._duration_s = len(y) / float(sr)
        self._buffer = QtCore.QBuffer(self)
        self._buffer.setData(self._data)
        self._buffer.open(QtCore.QIODevice.ReadOnly)
        self._sink = QtMultimedia.QAudioSink(device, fmt, self)
        # Kein stateChanged-Signal: PySide6 kann QAudio::State in der .exe nicht
        # an Python-Slots übergeben. Das Ende erkennt _tick über state().
        self._start_s, self._end_s, self._speed = start_s, end_s, speed
        self._t_started = time.monotonic()
        self._sink.start(self._buffer)
        self._timer.start()
        self.playingChanged.emit(True)
        return True

    def stop(self) -> None:
        self._timer.stop()
        if self._sink is not None:
            sink, self._sink = self._sink, None
            sink.stop()
            sink.deleteLater()
            self.playingChanged.emit(False)
        if self._buffer is not None:
            self._buffer.close()
            self._buffer = None

    def _tick(self) -> None:
        if self._sink is None:
            return
        played = self._sink.processedUSecs() / 1e6
        if played <= 0:
            played = time.monotonic() - self._t_started
        t = self._start_s + played * self._speed
        self.positionChanged.emit(min(t, self._end_s))
        finished = self._buffer is not None and self._buffer.atEnd()
        idle = self._sink.state() in (QtMultimedia.QAudio.State.IdleState, QtMultimedia.QAudio.State.StoppedState)
        # Sicherheitsnetz, falls ein Treiber nie in den Ruhezustand wechselt
        overdue = time.monotonic() - self._t_started > self._duration_s + 1.0
        if finished and (idle or overdue):
            self.stop()
            self.finished.emit()


class Recorder(QtCore.QObject):
    """Nimmt vom gewählten Mikrofon auf. Meldet laufend Pegel und Übersteuerung."""

    level = QtCore.Signal(float, bool)  # Spitzenpegel in dBFS seit der letzten Meldung, übersteuert?
    failed = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source: QtMultimedia.QAudioSource | None = None
        self._io = None
        self._chunks: list[np.ndarray] = []
        self._channels = 1
        self._fmt = "int16"
        self.sample_rate = 48000
        self.clipped_total = 0

    @staticmethod
    def devices() -> list:
        return list(QtMultimedia.QMediaDevices.audioInputs())

    @staticmethod
    def default_device():
        return QtMultimedia.QMediaDevices.defaultAudioInput()

    def is_recording(self) -> bool:
        return self._source is not None

    def duration_s(self) -> float:
        return sum(len(c) for c in self._chunks) / float(self.sample_rate)

    def start(self, device) -> bool:
        self.stop()
        if device is None or device.isNull():
            self.failed.emit("Kein Mikrofon gefunden.")
            return False
        fmt = _choose_format(device, 48000)
        self.sample_rate = fmt.sampleRate()
        self._channels = fmt.channelCount()
        self._fmt = _FMT.get(fmt.sampleFormat(), "float")
        self._chunks = []
        self.clipped_total = 0
        self._source = QtMultimedia.QAudioSource(device, fmt, self)
        self._source.setBufferSize(int(self.sample_rate * self._channels * 4 * 0.5))
        self._io = self._source.start()
        if self._io is None:
            self._source = None
            self.failed.emit("Das Mikrofon konnte nicht geöffnet werden.")
            return False
        self._io.readyRead.connect(self._read)
        return True

    def _read(self) -> None:
        if self._io is None:
            return
        data = bytes(self._io.readAll())
        if not data:
            return
        y = from_pcm(data, self._channels, self._fmt)
        self._chunks.append(y)
        peak = float(np.max(np.abs(y))) if len(y) else 0.0
        clipped = peak >= 0.99
        if clipped:
            self.clipped_total += int(np.sum(np.abs(y) >= 0.99))
        self.level.emit(20 * np.log10(peak + 1e-9), clipped)

    def stop(self) -> np.ndarray:
        if self._source is not None:
            self._read()
            self._source.stop()
            self._source.deleteLater()
            self._source = None
            self._io = None
        return np.concatenate(self._chunks) if self._chunks else np.zeros(0, dtype=np.float32)
