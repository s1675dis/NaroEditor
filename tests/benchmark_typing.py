"""改行・IME入力を一定の時刻に投入し、Qt が処理を始めるまでの待ち時間を測る。"""
import os
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "windows")
import test_editor as fixture
from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QInputMethodEvent, QKeyEvent, QTextCursor
from PyQt6.QtTest import QTest


class InputTiming(QObject):
    def __init__(self):
        super().__init__()
        self.delays = []

    def eventFilter(self, obj, event):
        if hasattr(event, "due"):
            self.delays.append((time.perf_counter() - event.due) * 1000)
        return False


def send_input(editor, intervals):
    # GUI が描画で止まっても、次の入力時刻を遅らせない。
    due = time.perf_counter()
    for i, interval in enumerate(intervals):
        due += interval
        time.sleep(max(0, due - time.perf_counter()))
        key = i % 8
        if key == 0:
            event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return,
                              Qt.KeyboardModifier.NoModifier, "\r")
        elif key == 7:
            event = QInputMethodEvent()
            event.setCommitString("さくら")
        else:
            text = ("ｓ", "さ", "さｋ", "さく", "さくｒ", "さくら")[key - 1]
            event = QInputMethodEvent(text, [])
        event.due = due
        fixture.app.postEvent(editor, event)


class TypingBenchmark(unittest.TestCase):
    setUp = fixture.EditorTests.setUp
    close_window = fixture.EditorTests.close_window

    def test_typing(self):
        self.window.resize(1500, 800)
        self.window._preview_mode = "dock"
        self.window._toggle_preview()
        original = ("長い文章が複数行に折り返されます。" * 3 + "\n") * 4000 + "本文"
        mixed = [0.480 if i % 32 == 3 else 0.310 if i % 24 == 0
                 else 0.045 + 0.009 * (i % 7) for i in range(192)]
        for dock, intervals in [(False, [0.070] * 96), (True, [0.070] * 96), (True, mixed)]:
            self.window._dock_pane.setVisible(dock)
            self.ed.setPlainText(original)
            self.ed.moveCursor(QTextCursor.MoveOperation.End)
            self.ed.setFocus()
            self.window._force_preview_update()
            fixture.app.processEvents()
            timing = InputTiming()
            self.ed.installEventFilter(timing)
            sender = threading.Thread(target=send_input, args=(self.ed, intervals))
            sender.start()
            while sender.is_alive():
                fixture.app.processEvents()
                time.sleep(0.001)
            sender.join()
            QTest.qWait(700)
            self.ed.removeEventFilter(timing)
            expected = original + "\nさくら" * (len(intervals) // 8)
            self.assertEqual(self.ed.toPlainText(), expected)
            if dock:
                browser = self.window._dock_pane._view.browser
                self.assertEqual(browser._line_cache, expected.split("\n"))
            self.assertEqual(len(timing.delays), len(intervals))
            late = sum(ms > interval * 1000 for ms, interval in zip(timing.delays, intervals[1:]))
            print(f"dock={dock} events={len(intervals)} max={max(timing.delays):.2f}ms late={late}")


if __name__ == "__main__":
    fixture.app.setStyle("Fusion")
    fixture.app.setStyleSheet(fixture.n.APP_QSS)
    unittest.main()
