"""現在の原稿の読み上げ。接続先は同じPCの音声合成アプリだけに限定する。"""

import ctypes
from ctypes import wintypes
import json
import os
import re
import struct
import subprocess
import sys
import time
from urllib.parse import urlencode

from PyQt6.QtCore import QBuffer, QIODevice, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtNetwork import (
    QHostAddress, QNetworkAccessManager, QNetworkProxy, QNetworkReply, QNetworkRequest,
    QTcpSocket,
)
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout,
)


PORTS = {"AivisSpeech": 10101, "VOICEVOX": 50021, "棒読みちゃん": 50001}
_BREAK = re.compile(r'[。！？!?]+[」』”）】]*')


def speech_chunks(text: str, limit: int = 120):
    """長い段落では文末、読点、文字数の順に区切り位置を選ぶ。"""
    for line in text.splitlines():
        line = line.strip()
        start = 0
        while start < len(line):
            end = start + limit
            if end < len(line):
                breaks = list(_BREAK.finditer(line, start, end))
                if breaks:
                    end = breaks[-1].end()
                else:
                    comma = max(line.rfind(c, start, end) for c in "、，,　 ")
                    if comma >= start:
                        end = comma + 1
            part = line[start:end].strip()
            if part:
                yield part
            start = end


def bouyomi_packet(text: str) -> bytes:
    data = text.encode("utf-8")
    # Talk, 速度・音程・音量・声はアプリ側の設定、UTF-8、バイト長
    return struct.pack("<HhhhhBI", 1, -1, -1, -1, 0, 0, len(data)) + data


def _valid_exe(path):
    return (os.path.isabs(path) and path.lower().endswith(".exe")
            and os.path.isfile(path) and os.path.normcase(os.path.realpath(path))
            != os.path.normcase(os.path.realpath(sys.executable)))


def _is_running(path):
    """起動途中やポート違いでも、同じ実行ファイルをもう一度開かない。"""
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    pids = (wintypes.DWORD * 8192)()
    size = wintypes.DWORD()
    if not kernel.K32EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(size)):
        raise ctypes.WinError()
    target = os.path.normcase(os.path.realpath(path))
    image = ctypes.create_unicode_buffer(32768)
    for pid in pids[:size.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        try:
            length = wintypes.DWORD(len(image))
            if kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, image, ctypes.byref(length)):
                if os.path.normcase(image.value) == target:
                    return True
        finally:
            kernel.CloseHandle(wintypes.HANDLE(handle))
    return False


def launch_reader(path):
    if not _valid_exe(path):
        raise OSError("「設定」で読み上げアプリの実行ファイル（.exe）を指定してください。")
    if _is_running(path):
        return
    env = os.environ.copy()
    # PyInstaller の DLL や Qt プラグインを外部アプリに読み込ませない。
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        root = os.path.normcase(bundle) + os.sep
        for key in ("PATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH"):
            if key in env:
                env[key] = os.pathsep.join(
                    p for p in env[key].split(os.pathsep)
                    if not (os.path.normcase(p) + os.sep).startswith(root))
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        subprocess.Popen([path], cwd=os.path.dirname(path), env=env)
    finally:
        if bundle:
            ctypes.windll.kernel32.SetDllDirectoryW(bundle)


class SpeechSettingsDialog(QDialog):
    def __init__(self, parent, settings):
        super().__init__(parent)
        self.setWindowTitle("読み上げアプリの設定")
        self.resize(620, 240)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)
        hint = QLabel("読み上げ画面を開くと、選択中のアプリを自動で起動します。\n"
                      "手動で起動するアプリは、実行ファイルの欄を空にしてください。")
        layout.addWidget(hint)
        grid = QGridLayout()
        grid.setColumnStretch(1, 1)
        self.engine = QComboBox()
        self.engine.addItems(list(PORTS))
        self.engine.setCurrentText(settings.get("engine", "AivisSpeech"))
        grid.addWidget(QLabel("使用するアプリ"), 0, 0)
        grid.addWidget(self.engine, 0, 1)
        self.paths = {}
        for row, name in enumerate(PORTS, 1):
            field = QLineEdit(settings.get("paths", {}).get(name, ""))
            field.setClearButtonEnabled(True)
            field.setPlaceholderText("実行ファイル（.exe）を指定すると自動起動")
            self.paths[name] = field
            browse = QPushButton("参照…")
            browse.clicked.connect(lambda _, key=name: self._browse(key))
            grid.addWidget(QLabel(name), row, 0)
            grid.addWidget(field, row, 1)
            grid.addWidget(browse, row, 2)
        layout.addLayout(grid)
        buttons = QHBoxLayout()
        buttons.addStretch()
        save = QPushButton("保存")
        save.setDefault(True)
        save.clicked.connect(self.accept)
        cancel = QPushButton("キャンセル")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

    def _browse(self, name):
        field = self.paths[name]
        path, _ = QFileDialog.getOpenFileName(
            self, f"{name} の実行ファイルを選択", field.text(), "実行ファイル (*.exe)")
        if path:
            field.setText(os.path.normpath(path))

    def accept(self):
        self.executables = {}
        for name, field in self.paths.items():
            path = field.text().strip().strip('"')
            if not path:
                continue
            if not _valid_exe(path):
                QMessageBox.warning(self, "実行ファイルの確認",
                                    f"{name} の実行ファイル（.exe）を選び直してください。")
                field.setFocus()
                return
            self.executables[name] = os.path.normpath(path)
        super().accept()


class SpeechDialog(QDialog):
    settingsChanged = pyqtSignal(dict)

    def __init__(self, parent, settings, colors):
        super().__init__(parent)
        self.setWindowTitle("読み上げ")
        self.resize(570, 410)
        self.setStyleSheet(f"""
            QComboBox, QSpinBox, QComboBox QAbstractItemView, QPlainTextEdit {{
                background: {colors['input']}; color: {colors['fg']};
                border: 1px solid {colors['select']}; border-radius: 4px; padding: 5px;
                selection-background-color: {colors['select']};
            }}
            QPlainTextEdit {{ background: {colors['bg']}; padding: 10px; font: 11pt "Yu Gothic UI"; }}
            QPushButton#play:enabled {{ background: {colors['accent']}; color: {colors['bg_bar']}; }}
            QPushButton:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {colors['fg_dim']}; }}
        """)
        self._settings = settings.copy()
        self._net = QNetworkAccessManager(self)
        self._net.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        self._reply = self._socket = None
        self._startup = QTimer(self)
        self._startup.setSingleShot(True)
        self._startup.timeout.connect(self._probe)
        self._deadline = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._poll_bouyomi)
        self._player = self._buffer = None
        self._next_audio = None
        self._chunks = []
        self._index = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        row = QHBoxLayout()
        self.engine = QComboBox()
        self.engine.addItems(list(PORTS))
        self.engine.setCurrentText(settings.get("engine", "AivisSpeech"))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        row.addWidget(QLabel("読み上げアプリ"))
        row.addWidget(self.engine, 1)
        row.addWidget(QLabel("ポート"))
        row.addWidget(self.port)
        self.settings_button = QPushButton("設定…")
        self.settings_button.clicked.connect(self.edit_settings)
        row.addWidget(self.settings_button)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.voice = QComboBox()
        self.voice.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.refresh = QPushButton("話者を更新")
        row.addWidget(QLabel("話者"))
        row.addWidget(self.voice, 1)
        row.addWidget(self.refresh)
        layout.addLayout(row)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        copy = QPushButton("読み上げ用テキストをコピー")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.preview.toPlainText()))
        row.addWidget(copy)
        row.addStretch()
        self.play = QPushButton("読み上げ開始")
        self.play.setObjectName("play")
        self.stop = QPushButton("停止")
        self.stop.setEnabled(False)
        row.addWidget(self.play)
        row.addWidget(self.stop)
        layout.addLayout(row)
        self.play.clicked.connect(self._start)
        self.stop.clicked.connect(self.cancel)
        self.engine.currentTextChanged.connect(self._change_engine)
        self.refresh.clicked.connect(self._voices)
        self.port.valueChanged.connect(self._port_changed)
        self.port.editingFinished.connect(self._port_edited)
        self.finished.connect(self.cancel)

    @property
    def _bouyomi(self):
        return self.engine.currentText() == "棒読みちゃん"

    @property
    def _exe(self):
        return self._settings.get("paths", {}).get(self.engine.currentText())

    def edit_settings(self):
        if self._chunks:
            QMessageBox.information(self, "読み上げ", "読み上げを停止してから設定を変更してください。")
            return
        dialog = SpeechSettingsDialog(self if self.isVisible() else self.parentWidget(),
                                      {**self._settings, "engine": self.engine.currentText()})
        dialog.setStyleSheet(self.styleSheet())
        if dialog.exec():
            name = dialog.engine.currentText()
            self._settings.update(engine=name, paths=dialog.executables)
            self.settingsChanged.emit(self._settings.copy())
            self.engine.blockSignals(True)
            self.engine.setCurrentText(name)
            self.engine.blockSignals(False)
            if self.isVisible():
                self._change_engine()
        dialog.deleteLater()

    def show_text(self, name, text):
        if not self._chunks:
            self.title.setText(f"送信する本文　{name}")
            self.preview.setPlainText(text)
            self._change_engine()
        self.show()
        self.raise_()
        self.activateWindow()

    def _change_engine(self):
        name = self.engine.currentText()
        self.port.setValue(self._settings.get(name, {}).get("port", PORTS[name]))
        self._voices()

    def _invalidate_voice(self):
        self._startup.stop()
        self._deadline = None
        self._abort_request()
        self._close_socket()
        self.voice.clear()
        self.play.setEnabled(self._bouyomi and not self._exe)
        if not self.play.isEnabled():
            self.status.setText("ポートを確認し、再接続してください。" if self._bouyomi else
                                "ポートを確認し、話者を更新してください。")

    def _port_changed(self):
        if not self._bouyomi or self._exe:
            self._invalidate_voice()

    def _port_edited(self):
        if self.voice.count() == 0 and self._reply is None and self._deadline is None:
            self._voices()

    def _voices(self):
        self._invalidate_voice()
        self.voice.setPlaceholderText("" if self._bouyomi else "アプリを起動して話者を更新")
        self.refresh.setText("再接続" if self._bouyomi else "話者を更新")
        self.refresh.setEnabled(not self._bouyomi or bool(self._exe))
        self.voice.setEnabled(not self._bouyomi)
        self.stop.setText("送信停止" if self._bouyomi else "停止")
        if self._bouyomi:
            self.voice.addItem("棒読みちゃん側の設定")
            self.voice.setCurrentIndex(0)
            if not self._exe:
                self.status.setText("棒読みちゃんのSocket連携を有効にしてください。送信済みの音声は棒読みちゃん側で停止できます。")
                return
        self.status.setText("読み上げアプリに接続しています…")
        self._probe()

    def _probe(self):
        if self._bouyomi:
            # 起動確認には本文を送らず、待機中の件数だけを問い合わせる。
            self._tcp(struct.pack("<H", 0x0130), poll=True, probe=True)
        else:
            self._request("speakers", self._set_voices)

    def _wait_for_app(self):
        name = self.engine.currentText()
        if self._deadline is None:
            try:
                launch_reader(self._exe)
            except OSError as exc:
                self.status.setText(f"{name} を起動できません。{exc}")
                return
            self._deadline = time.monotonic() + 90
        if time.monotonic() >= self._deadline:
            self._deadline = None
            self.status.setText(f"{name} の起動を確認できません。アプリの設定とポート {self.port.value()} を確認してください。")
            return
        self.status.setText(f"{name} の起動を待っています…")
        self._startup.start(1000)

    def _set_voices(self, data):
        self._deadline = None
        try:
            voices = [(f"{s['name']}（{v['name']}）", int(v["id"]))
                      for s in json.loads(data) for v in s["styles"]
                      if v.get("type", "talk") == "talk"]
        except (ValueError, KeyError, TypeError, AttributeError):
            voices = []
        if not voices:
            self.status.setText("利用可能な話者が見つかりません。音声モデルとポートを確認してください。")
            return
        for label, style in voices:
            self.voice.addItem(label, style)
        saved = self._settings.get(self.engine.currentText(), {}).get("style")
        self.voice.setCurrentIndex(max(0, self.voice.findData(saved)))
        self.play.setEnabled(True)
        self.status.setText("上の本文を、このPCで起動しているアプリに送ります。")

    def _abort_request(self):
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.abort()

    def _request(self, endpoint, callback, params=None, body=None):
        url = f"http://127.0.0.1:{self.port.value()}/{endpoint}"
        if params:
            url += "?" + urlencode(params)
        request = QNetworkRequest(QUrl(url))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        if endpoint == "speakers":
            request.setTransferTimeout(1500 if self._exe and self._deadline is None else 5000)
        else:
            request.setTransferTimeout(90000)
        if body is None:
            reply = self._net.get(request)
        else:
            request.setRawHeader(b"Content-Type", b"application/json")
            reply = self._net.post(request, body)
        self._reply = reply

        def finished():
            reply.deleteLater()
            if reply is not self._reply:
                return
            self._reply = None
            code = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if reply.error() != QNetworkReply.NetworkError.NoError or code != 200:
                errors = QNetworkReply.NetworkError
                if endpoint == "speakers" and self._exe and (
                        (code is None and reply.error() in (errors.ConnectionRefusedError,
                         errors.TimeoutError, errors.OperationCanceledError))
                        or (self._deadline is not None and code in (None, 502, 503))):
                    self._net.clearConnectionCache()
                    self._wait_for_app()
                    return
                if code:
                    self.cancel(f"読み上げアプリがエラーを返しました（HTTP {code}）。話者と設定を確認してください。")
                else:
                    self._connection_error()
                return
            callback(bytes(reply.readAll()))

        reply.finished.connect(finished)

    def _connection_error(self):
        name = self.engine.currentText()
        self.cancel(f"{name} と通信できません。アプリを起動し、ポート {self.port.value()} を確認してください。")

    def _start(self):
        if self._chunks:
            return
        self._chunks = list(speech_chunks(self.preview.toPlainText()))
        if not self._chunks:
            self.status.setText("読み上げる本文がありません。")
            return
        name = self.engine.currentText()
        self._settings["engine"] = name
        self._settings[name] = {"port": self.port.value(), "style": self.voice.currentData()}
        self.settingsChanged.emit(self._settings.copy())
        self._index = 0
        for widget in (self.engine, self.port, self.voice, self.refresh, self.play, self.settings_button):
            widget.setEnabled(False)
        self.stop.setEnabled(True)
        if self._bouyomi:
            self._send_bouyomi()
        else:
            self.status.setText("音声を作成しています…")
            self._synthesize()

    def _synthesize(self):
        style = self.voice.currentData()
        def synthesize(query):
            self._request("synthesis", self._audio_ready, {"speaker": style}, query)
        self._request("audio_query", synthesize,
                      {"speaker": style, "text": self._chunks[self._index]}, b"")

    def _audio_ready(self, data):
        if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            self.cancel("読み上げアプリから音声を取得できませんでした。")
            return
        self._next_audio = data
        if self._buffer is None:
            self._play_next()

    def _play_next(self):
        from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._output = QAudioOutput(self)
            self._player.setAudioOutput(self._output)
            self._player.mediaStatusChanged.connect(self._media_status)
            self._player.errorOccurred.connect(self._audio_error)
        self._buffer = QBuffer(self)
        self._buffer.setData(self._next_audio)
        self._next_audio = None
        self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        self._index += 1
        self.status.setText(f"読み上げ中　{self._index} / {len(self._chunks)}")
        self._player.setSourceDevice(self._buffer, QUrl("speech.wav"))
        self._player.play()
        # 再生と並行して次の一件だけを先読みする。
        if self._index < len(self._chunks):
            self._synthesize()

    def _audio_error(self, error, message):
        if self._chunks:
            self.cancel("音声を再生できませんでした。" + message)

    def _media_status(self, status):
        if status != self._player.MediaStatus.EndOfMedia or self._buffer is None:
            return
        self._release_audio()
        if self._next_audio is not None:
            self._play_next()
        elif self._index >= len(self._chunks):
            self.cancel("読み上げが終わりました。")
        else:
            self.status.setText("次の音声を作成しています…")

    def _release_audio(self):
        if self._buffer is not None:
            buffer, self._buffer = self._buffer, None
            self._player.stop()
            self._player.setSource(QUrl())
            buffer.deleteLater()

    def _send_bouyomi(self):
        self._tcp(bouyomi_packet(self._chunks[self._index]))

    def _poll_bouyomi(self):
        # GetTaskCount。大量の文章を一括でキューに積まない。
        self._tcp(struct.pack("<H", 0x0130), poll=True)

    def _tcp(self, data, poll=False, probe=False):
        sock = QTcpSocket(self)
        self._socket = sock
        sock.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        timeout = QTimer(sock)
        timeout.setSingleShot(True)

        def failed():
            if self._socket is not sock:
                return
            if probe and (sock.state() == QTcpSocket.SocketState.ConnectingState
                          or sock.error() == QTcpSocket.SocketError.ConnectionRefusedError
                          or self._deadline is not None):
                self._close_socket()
                self._wait_for_app()
                return
            self._connection_error()

        def sent():
            if self._socket is not sock:
                return
            if poll:
                if sock.bytesAvailable() < 4:
                    return
                pending, = struct.unpack("<I", bytes(sock.read(4)))
                self._close_socket()
                if probe:
                    self._deadline = None
                    self.play.setEnabled(True)
                    self.status.setText("棒読みちゃんに接続しました。送信済みの音声は棒読みちゃん側で停止できます。")
                elif pending:
                    self._timer.start(500)
                else:
                    self._send_bouyomi()
            elif sock.bytesToWrite() == 0:
                self._close_socket()
                self._index += 1
                if self._index == len(self._chunks):
                    self.cancel("棒読みちゃんに全文を送信しました。")
                else:
                    self.status.setText(f"棒読みちゃんに送信中　{self._index} / {len(self._chunks)}")
                    self._timer.start(300)

        timeout.timeout.connect(failed)
        timeout.start(1000 if probe else 4000)
        sock.connected.connect(lambda: sock.write(data) if self._socket is sock else None)
        sock.errorOccurred.connect(failed)
        (sock.readyRead if poll else sock.bytesWritten).connect(sent)
        sock.connectToHost(QHostAddress.SpecialAddress.LocalHost, self.port.value())

    def _close_socket(self):
        sock, self._socket = self._socket, None
        if sock is not None:
            sock.disconnectFromHost()
            sock.deleteLater()

    def cancel(self, message=None):
        self._timer.stop()
        self._startup.stop()
        self._deadline = None
        self._abort_request()
        self._close_socket()
        self._chunks = []
        self._next_audio = None
        self._release_audio()
        self.stop.setEnabled(False)
        self.settings_button.setEnabled(True)
        self.engine.setEnabled(True)
        self.port.setEnabled(True)
        self.play.setEnabled(self._bouyomi or self.voice.count() > 0)
        self.voice.setEnabled(not self._bouyomi)
        self.refresh.setEnabled(not self._bouyomi or bool(self._exe))
        if not isinstance(message, str):
            message = ("送信を停止しました。送信済みの音声は棒読みちゃん側で停止できます。"
                       if self._bouyomi else "読み上げを停止しました。")
        self.status.setText(message)
