"""Exercise the local speech protocols without sending manuscripts to installed apps."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path
import select
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, APPDATA=home):
    import NaroEditor as n
from PyQt6.QtTest import QTest
from speech import SpeechDialog, SpeechSettingsDialog, _is_running, launch_reader, speech_chunks

app = n.QApplication.instance() or n.QApplication([])
app.setQuitOnLastWindowClosed(False)


class LocalEngine(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, content_type, data):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.server.requests.append(self.path)
        styles = [{"name": "歌", "type": "sing", "id": 2},
                  {"name": "通常", "type": "talk", "id": 123456789},
                  {"name": "朗読", "id": 0}]
        self.send("application/json", json.dumps([{"name": "話者", "styles": styles}]).encode())

    def do_POST(self):
        url = urlsplit(self.path)
        data = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append((url.path, parse_qs(url.query), data))
        if url.path == "/audio_query":
            self.send("application/json", b'{"speedScale":1.0}')
        else:
            fp = io.BytesIO()
            with wave.open(fp, "wb") as out:
                out.setparams((1, 2, 24000, 0, "NONE", ""))
                out.writeframes(bytes(getattr(self.server, "audio_bytes", 9600)))  # 無音
            self.send("audio/wav", fp.getvalue())


class SpeechTests(unittest.TestCase):
    def test_ruby_emphasis_and_plain_text(self):
        for source, expected in [
            ("|鈴木《さとう》", "さとう"),
            ("｜鈴木《さとう》と明日《あす》会う。", "さとうとあす会う。"),
            ("|Ａさん《えーさん》[[rb:鈴木 > さとう]]", "えーさんさとう"),
            ("|強《・》|調《・》と《《傍点》》[[emphasismark:文字 > ﹅]]", "強調と傍点文字"),
            ("|名前《》・[[rb:名前 > ]]・書きかけ《", "名前・名前・書きかけ《"),
            ("空白　😀\n\n「そのまま」\n", "空白　😀\n\n「そのまま」\n"),
            ("|途中\n《読み》\n[[rb:未完成 >\n次の行]]", "|途中\n《読み》\n[[rb:未完成 >\n次の行]]"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(n.reading_text(source), expected)

    def test_long_paragraph_keeps_order_and_last_sentence(self):
        raw = "「|鈴木《さとう》さん！」" + "本" * 20000 + "、" + "文" * 150 + "。\n\n最終行"
        parts = list(speech_chunks(n.reading_text(raw)))
        self.assertEqual(parts[0], "「さとうさん！」")
        self.assertTrue(all(0 < len(p) <= 120 for p in parts))
        self.assertEqual("".join(parts), n.reading_text(raw).replace("\n", ""))

    def dialog(self, name, port, text, exe=None):
        settings = {"engine": name, name: {"port": port}}
        if exe:
            settings["paths"] = {name: exe}
        dialog = SpeechDialog(None, settings, n.C)
        dialog.setAttribute(n.Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show_text("test.txt", n.reading_text(text))
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        return dialog

    def wait_for(self, check, dialog):
        for _ in range(300):
            QTest.qWait(20)
            if check():
                return
        self.fail(dialog.status.text())

    def test_settings_browse_validate_and_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "日本語 アプリ.exe"
            path.touch()
            settings = SpeechSettingsDialog(None, {"paths": {"VOICEVOX": str(path)}})
            self.addCleanup(settings.deleteLater)
            settings.paths["VOICEVOX"].clear()
            settings.paths["棒読みちゃん"].setText("missing.exe")
            with patch.object(n.QMessageBox, "warning") as warning:
                settings.accept()
                warning.assert_called_once()
                self.assertFalse(settings.result())
            with patch.object(n.QFileDialog, "getOpenFileName", return_value=(path.as_posix(), "")):
                settings._browse("棒読みちゃん")
            settings.accept()
            self.assertTrue(settings.result())
            self.assertEqual(settings.executables, {"棒読みちゃん": str(path)})

    def test_launch_path_and_no_second_instance(self):
        self.assertTrue(_is_running(sys.executable))
        with tempfile.TemporaryDirectory() as directory, patch("speech.subprocess.Popen") as start:
            path = Path(directory) / "読み上げ (test).exe"
            with self.assertRaises(OSError):
                launch_reader(str(path))
            path.touch()
            with patch("speech._is_running", return_value=True):
                launch_reader(str(path))
            start.assert_not_called()
            launch_reader(str(path))
            self.assertEqual(start.call_args.args, ([str(path)],))
            self.assertEqual(start.call_args.kwargs["cwd"], directory)
            self.assertFalse(start.call_args.kwargs.get("shell", False))

    def test_auto_launch_http_then_reuse_and_no_text_before_play(self):
        server = HTTPServer(("127.0.0.1", 0), LocalEngine, bind_and_activate=False)
        server.server_bind()
        server.requests = []
        self.addCleanup(server.server_close)
        def start(path):
            server.server_activate()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
        with patch("speech.launch_reader", side_effect=start) as launch:
            dialog = self.dialog("VOICEVOX", server.server_port, "原稿", "sample.exe")
            self.wait_for(dialog.play.isEnabled, dialog)
            dialog.refresh.click()
            self.wait_for(dialog.play.isEnabled, dialog)
            launch.assert_called_once_with("sample.exe")
            self.assertEqual(server.requests, ["/speakers", "/speakers"])

    def test_bouyomi_auto_launch_probes_without_text(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            with patch("speech.launch_reader", side_effect=lambda _: listener.listen()) as launch:
                dialog = self.dialog("棒読みちゃん", listener.getsockname()[1], "原稿", "reader.exe")
                self.wait_for(lambda: bool(launch.call_count) and select.select([listener], [], [], 0)[0], dialog)
                with listener.accept()[0] as conn:
                    self.wait_for(lambda: select.select([conn], [], [], 0)[0], dialog)
                    self.assertEqual(conn.recv(1024), b"\x30\x01")
                    conn.sendall(bytes(4))
                    self.wait_for(dialog.play.isEnabled, dialog)
                launch.assert_called_once_with("reader.exe")
                self.assertIn("接続しました", dialog.status.text())

    def test_wait_only_launches_once_and_cancels_on_switch(self):
        with socket.socket() as sock, patch("speech.launch_reader") as launch:
            sock.bind(("127.0.0.1", 0))
            dialog = self.dialog("AivisSpeech", sock.getsockname()[1], "本文", "test.exe")
            self.wait_for(dialog._startup.isActive, dialog)
            self.assertFalse(dialog.play.isEnabled())
            dialog._wait_for_app()
            launch.assert_called_once_with("test.exe")
            dialog.engine.setCurrentText("棒読みちゃん")
            self.assertFalse(dialog._startup.isActive())
            self.assertIsNone(dialog._deadline)
            self.assertTrue(dialog.play.isEnabled())

    def test_speech_engines_and_playback(self):
        server = HTTPServer(("127.0.0.1", 0), LocalEngine)
        server.requests = []
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        for name, index, style in [("AivisSpeech", 0, "123456789"), ("VOICEVOX", 1, "0")]:
            with self.subTest(engine=name):
                server.requests.clear()
                dialog = self.dialog(name, server.server_port, "|鈴木《さとう》 & A+B?\n第二行")
                self.wait_for(dialog.play.isEnabled, dialog)
                self.assertEqual(dialog.voice.count(), 2)
                self.assertEqual(server.requests, ["/speakers"])
                dialog.voice.setCurrentIndex(index)
                dialog.play.click()
                self.wait_for(lambda: not dialog.stop.isEnabled(), dialog)
                self.assertIn("終わりました", dialog.status.text())
                expected = ["/speakers"]
                for text in ("さとう & A+B?", "第二行"):
                    expected.extend([
                        ("/audio_query", {"speaker": [style], "text": [text]}, b""),
                        ("/synthesis", {"speaker": [style]}, b'{"speedScale":1.0}'),
                    ])
                self.assertEqual(server.requests, expected)
                dialog.close()

    def test_bouyomi_queue_and_stop(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.setblocking(False)
            dialog = self.dialog("棒読みちゃん", listener.getsockname()[1], "|鈴木《さとう》😀\n次の行\n終わり")
            dialog.play.click()

            def receive(count, answer=None, size=4):
                self.wait_for(lambda: select.select([listener], [], [], 0)[0], dialog)
                with listener.accept()[0] as conn:
                    self.wait_for(lambda: select.select([conn], [], [], 0)[0], dialog)
                    conn.settimeout(1)
                    with conn.makefile("rb") as stream:
                        packet = stream.read(count)
                    if answer is not None:
                        conn.sendall(answer.to_bytes(size, "little"))
                    return packet

            data = "さとう😀".encode()
            packet = receive(15 + len(data))
            self.assertEqual(struct.unpack("<HhhhhBI", packet[:15]), (1, -1, -1, -1, 0, 0, len(data)))
            self.assertEqual(packet[15:], data)
            self.assertEqual(receive(2, 1), b"\x30\x01")
            self.assertEqual(receive(2, 0), b"\x30\x01")
            self.assertEqual(receive(2, 1, 1), b"\x20\x01")
            self.assertEqual(dialog._current.line, 0)
            dialog.pause.click()
            self.assertEqual(receive(2), b"\x10\x00")
            self.assertEqual(dialog.pause.text(), "再開")
            QTest.qWait(450)
            with self.assertRaises(BlockingIOError):
                listener.accept()
            dialog.pause.click()
            self.assertEqual(receive(2), b"\x20\x00")
            self.assertEqual(receive(2, 0), b"\x30\x01")
            self.assertEqual(receive(2, 0, 1), b"\x20\x01")
            self.assertEqual(receive(15 + len("次の行".encode()))[15:].decode(), "次の行")
            dialog.previous.click()
            self.assertEqual(receive(2), b"\x30\x00")
            self.assertEqual(receive(15 + len(data))[15:], data)
            dialog.next.click()
            self.assertEqual(receive(2), b"\x30\x00")
            self.assertEqual(receive(15 + len("次の行".encode()))[15:].decode(), "次の行")
            dialog.stop.click()
            self.assertEqual(receive(2), b"\x30\x00")
            QTest.qWait(600)
            with self.assertRaises(BlockingIOError):
                listener.accept()

    def test_navigation_skips_empty_lines_and_parts_and_keeps_pause(self):
        dialog = self.dialog("棒読みちゃん", 50001, "\n" + "長" * 300 + "\n　\n|鈴木《さとう》\n末尾\n")
        sent = []
        with patch.object(dialog, "_send_bouyomi", side_effect=lambda: sent.append(dialog._current.text)):
            dialog.play.click()
            self.assertFalse(dialog.previous.isEnabled())
            self.assertEqual(sent, ["長" * 120])
            dialog.next.click()
            self.assertEqual(sent[-1], "さとう")
            self.assertEqual(dialog._current.line, 3)
            dialog.pause.click()
            dialog.next.click()
            self.assertFalse(dialog.next.isEnabled())
            self.assertEqual(dialog.pause.text(), "再開")
            self.assertEqual(len(sent), 2)
            dialog.pause.click()
            self.assertEqual(sent[-1], "末尾")
            dialog.previous.click()
            dialog.previous.click()
            self.assertEqual(dialog._current.part, 0)
            self.assertEqual(dialog._current.line, 1)
            self.assertFalse(dialog.previous.isEnabled())
            dialog.stop.click()
            self.assertFalse(dialog.pause.isEnabled())
            self.assertEqual(dialog.preview.extraSelections(), [])

    def test_pause_resume_during_load_waits_for_loaded_media(self):
        from PyQt6.QtMultimedia import QMediaPlayer
        with patch.object(SpeechDialog, "_request"):
            dialog = self.dialog("AivisSpeech", 10101, "一行")
            dialog._set_voices(b'[{"name":"test","styles":[{"name":"talk","id":1}]}]')
            player = Mock()
            player.MediaStatus = QMediaPlayer.MediaStatus
            dialog._player = player
            dialog.play.click()
            dialog._audio_ready(b"RIFF0000WAVE")
            dialog.pause.click()
            dialog.pause.click()
            player.play.assert_not_called()
            player.pause.assert_not_called()
            dialog._media_status(QMediaPlayer.MediaStatus.LoadedMedia)
            player.play.assert_called_once()
            self.assertFalse(dialog._loading_audio)
            dialog.stop.click()

    def test_pause_and_move_during_synthesis(self):
        server = HTTPServer(("127.0.0.1", 0), LocalEngine)
        server.requests = []
        server.audio_bytes = 36000
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        dialog = self.dialog("VOICEVOX", server.server_port, "先頭\n次の行\n最後")
        self.wait_for(dialog.play.isEnabled, dialog)
        dialog.play.click()
        dialog.pause.click()
        self.wait_for(lambda: dialog._next_audio is not None, dialog)
        self.assertIsNone(dialog._buffer)
        dialog.next.click()
        self.assertIsNone(dialog._next_audio)
        self.assertEqual(dialog._current.line, 1)
        dialog.pause.click()
        self.wait_for(lambda: dialog._buffer is not None and dialog._player.position() > 0, dialog)
        dialog.pause.click()
        self.wait_for(lambda: dialog._player.playbackState() == dialog._player.PlaybackState.PausedState, dialog)
        QTest.qWait(400)
        self.assertEqual(dialog._current.line, 1)
        dialog.pause.click()
        self.wait_for(lambda: dialog._current is None, dialog)
        self.assertIn("終わりました", dialog.status.text())

    def test_edit_invalidates_prefetched_audio_but_keeps_current_audio(self):
        server = HTTPServer(("127.0.0.1", 0), LocalEngine)
        server.requests = []
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        editor = n.QPlainTextEdit("再生中\n|鈴木《すずき》")
        dialog = self.dialog("AivisSpeech", server.server_port, "")
        dialog.bind_editor(editor, "原稿", n.reading_text)
        self.wait_for(dialog.play.isEnabled, dialog)
        dialog.play.click()
        self.wait_for(lambda: dialog._buffer is not None, dialog)
        dialog.pause.click()
        self.wait_for(lambda: dialog._next_audio is not None, dialog)
        self.assertEqual(dialog._requested_text, "すずき")
        audio = dialog._buffer
        cursor = n.QTextCursor(editor.document().lastBlock())
        cursor.select(n.QTextCursor.SelectionType.LineUnderCursor)
        cursor.insertText("|鈴木《さとう》")
        self.assertEqual(dialog.preview.toPlainText(), "再生中\nさとう")
        self.assertIsNone(dialog._next_audio)
        self.assertIs(dialog._buffer, audio)
        dialog.pause.click()
        self.wait_for(lambda: dialog._current is None, dialog)
        queries = [item[1]["text"][0] for item in server.requests if item[0] == "/audio_query"]
        self.assertEqual(queries, ["再生中", "すずき", "さとう"])
        dialog.close()

    def test_connection_failure_and_empty_manuscript(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            dialog = self.dialog("棒読みちゃん", sock.getsockname()[1], "　\n")
            dialog.play.click()
            self.assertIn("本文がありません", dialog.status.text())
            dialog.show_text("test", "本文")
            dialog.play.click()
            self.wait_for(dialog.play.isEnabled, dialog)
            self.assertIn("通信できません", dialog.status.text())
