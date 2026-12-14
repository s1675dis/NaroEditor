"""Windows / PyQt6 regression tests. All files and settings are temporary."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"
with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, APPDATA=home):
    import NaroEditor as n

app = n.QApplication.instance() or n.QApplication([])
app.setQuitOnLastWindowClosed(False)
Button = n.QMessageBox.StandardButton


def asset(path):
    data = path.read_bytes()
    return {"name": path.name, "browser_download_url": path.as_uri(),
            "size": len(data), "digest": "sha256:" + hashlib.sha256(data).hexdigest()}


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        recovery = self.root / "recovery"
        recovery.mkdir()
        paths = patch.multiple(n, _APP_DIR=tmp.name, _UPDATER_DIR=tmp.name,
                               _UPDATER_PATH=str(self.root / "updater.exe"),
                               _CONFIG_PATH=str(self.root / "config.json"),
                               _LOCK_PATH=str(self.root / "session.lock"),
                               _RECOVERY_DIR=str(recovery))
        paths.start()
        self.addCleanup(paths.stop)
        self.window = n.NaroEditor()
        self.window.show()
        app.processEvents()
        self.ed = self.window._editor
        self.addCleanup(self.close_window)

    def close_window(self):
        with patch.object(n.QMessageBox, "question", return_value=Button.Discard):
            self.window.close()
        self.window.deleteLater()
        n.QApplication.sendPostedEvents(None, n.QEvent.Type.DeferredDelete)

    def test_update_cancel_is_final(self):
        self.ed.insertPlainText("未保存")
        source = self.root / "new.tmp"
        source.write_bytes(b"MZ")
        with patch.object(n.QMessageBox, "question", side_effect=[Button.Cancel, Button.Discard]), \
             patch.object(self.window, "_start_updater_process") as start:
            self.window._apply_update("2", str(source))
            self.assertTrue(self.window.isVisible())
            self.assertFalse(source.exists())
            self.assertIsNone(self.window._update_pending)
            self.assertTrue(Path(n._LOCK_PATH).is_file())
            self.window.close()
            start.assert_not_called()

    def test_save_as_cancel_aborts_update(self):
        self.ed.insertPlainText("原稿")
        with patch.object(n.QMessageBox, "question", return_value=Button.Save), \
             patch.object(n.QFileDialog, "getSaveFileName", return_value=("", "")), \
             patch.object(self.window, "_start_updater_process") as start:
            self.window._apply_update("2", str(self.root / "new.tmp"))
            self.assertTrue(self.ed.document().isModified())
            self.assertTrue(self.window.isVisible())
            start.assert_not_called()

    def test_failed_launch_preserves_recovery(self):
        self.ed.insertPlainText("未保存")
        self.window._do_autosave()
        with patch.object(n.QMessageBox, "question", return_value=Button.Discard), \
             patch.object(n.QMessageBox, "critical") as error, \
             patch.object(self.window, "_start_updater_process", side_effect=OSError("failed")):
            self.window._apply_update("2", str(self.root / "new.tmp"))
            error.assert_called_once()
            self.assertTrue(self.window.isVisible())
            self.assertTrue(Path(n._LOCK_PATH).exists())
            self.assertTrue(list(Path(n._RECOVERY_DIR).glob("*.autosave")))

    def test_only_frozen_editor_can_update(self):
        with patch("subprocess.Popen") as launch:
            with self.assertRaises(OSError):
                self.window._start_updater_process("2", "new.tmp")
            launch.assert_not_called()
            with patch.object(sys, "frozen", True, create=True), \
                 patch.dict(os.environ, _MEIPASS2="stale", PYINSTALLER_RESET_ENVIRONMENT="0"):
                self.window._start_updater_process("2", "new.tmp")
                env = launch.call_args.kwargs["env"]
                self.assertNotIn("_MEIPASS2", env)
                self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
                self.assertEqual(os.environ["_MEIPASS2"], "stale")
                self.assertEqual(os.environ["PYINSTALLER_RESET_ENVIRONMENT"], "0")

    def test_rejected_download_does_not_install(self):
        old = Path(n._UPDATER_PATH)
        old.write_bytes(b"old")
        updater = self.root / "NaroEditorUpdater.exe"
        updater.write_bytes(b"MZnew")
        editor = self.root / "NaroEditor.exe"
        editor.write_bytes(b"MZbody")
        for invalid in ({"size": 10}, {"digest": "sha256:bad"}):
            dl = n._DownloadThread(asset(updater), {**asset(editor), **invalid})
            dl.run()
            self.assertTrue(dl.error)
            self.assertFalse(dl.source)
            self.assertEqual(old.read_bytes(), b"old")
            self.assertFalse(list(self.root.glob("*.tmp")))

    def test_incomplete_release_does_not_use_cached_updater(self):
        release = self.root / "release.json"
        release.write_text(json.dumps({"tag_name": "v1.3.0", "assets": [{"name": "NaroEditor.exe"}]}))
        with patch.object(n, "_GITHUB_API_LATEST", release.as_uri()):
            checker = n._UpdateChecker("1.2.34")
            checker.run()
            self.assertTrue(checker.error)
            self.assertIsNone(checker.release)
            current = n._UpdateChecker("1.3.0")
            current.run()
            self.assertFalse(current.error)
            self.assertIsNone(current.release)

    def test_split_pane_session_remembers_active_file(self):
        paths = [self.root / name for name in ("一.txt", "二.txt")]
        for path in paths:
            path.write_bytes(b"test")
            self.window._open_path(str(path))
        self.window._split_view("V")
        self.assertEqual(self.window._editor.file_path, str(paths[1]))
        self.window.close()
        cfg = n._load_cfg()
        self.assertEqual(cfg["session_files"][cfg["session_active_tab"]], str(paths[1]))

    def test_offline_update_from_release_to_session_save(self):
        assets = []
        for name in ("NaroEditorUpdater.exe", "NaroEditor.exe"):
            path = self.root / name
            path.write_bytes(b"MZ" + name.encode())
            assets.append(asset(path))
        release = self.root / "release.json"
        release.write_text(json.dumps({"tag_name": "v99.0", "assets": assets}))
        manuscript = self.root / "作品.txt"
        manuscript.write_text("原稿", encoding="utf-8")
        self.window._open_path(str(manuscript))
        self.ed.insertPlainText("新")
        from PyQt6.QtCore import QEventLoop
        loop = QEventLoop()
        with patch.object(n, "_GITHUB_API_LATEST", release.as_uri()), \
             patch.object(sys, "frozen", True, create=True), \
             patch.object(n.QMessageBox, "question", side_effect=[Button.Yes, Button.Save]), \
             patch.object(n.QMessageBox, "critical") as error, \
             patch.object(self.window, "_start_updater_process", side_effect=lambda *_: loop.quit()) as start:
            self.window._act_check_update.setEnabled(True)
            self.window._check_for_update()
            self.window._check_for_update_manual()
            n.QTimer.singleShot(5000, loop.quit)
            loop.exec()
            error.assert_not_called()
            start.assert_called_once()
            version, source = start.call_args.args
            self.assertEqual(version, "99.0")
            self.assertEqual(Path(source).read_bytes(), b"MZNaroEditor.exe")
            self.assertEqual(Path(n._UPDATER_PATH).read_bytes(), b"MZNaroEditorUpdater.exe")
            self.assertEqual(n._load_cfg()["session_files"], [str(manuscript)])
            self.assertFalse(Path(n._LOCK_PATH).exists())
            self.assertEqual(manuscript.read_text(encoding="utf-8"), "新原稿")

    def test_save_failure_preserves_file_path_and_lock(self):
        path = self.root / "原稿.txt"
        path.write_bytes(b"original")
        self.window._open_path(str(path))
        self.ed.file_encoding = "cp932"
        self.ed.insertPlainText("😀")
        with patch.object(n.QMessageBox, "warning") as warning:
            self.window._save_file()
            warning.assert_called_once()
        self.assertEqual(path.read_bytes(), b"original")
        with patch.object(n.QFileDialog, "getSaveFileName", return_value=(str(self.root / "missing" / "x.txt"), "")), \
             patch.object(n.QMessageBox, "critical") as error:
            self.window._save_as()
            error.assert_called_once()
        self.assertTrue(self.ed.document().isModified())
        self.assertEqual(self.ed.file_path, str(path))
        self.assertEqual(self.ed.file_encoding, "cp932")
        self.assertTrue(self.window._lock_mgr._handles)
        self.ed.file_encoding = "utf-8"
        self.window._save_file()
        self.assertEqual(path.read_text(encoding="utf-8"), "😀original")
        with self.assertRaises(PermissionError):
            path.rename(self.root / "moved.txt")

    def test_unicode_search_and_replace(self):
        self.ed.setPlainText("😀𠮷 あ1 あ2 あ3")
        dialog = n.SearchReplaceDialog(self.window, self.ed, "replace")
        dialog._re_cb.setChecked(True)
        dialog._search.setText(r"あ(\d)")
        dialog._replace.setText(r"い\1")
        dialog._find_prev()
        self.assertEqual(self.ed.textCursor().selectedText(), "あ3")
        dialog._find_next()
        dialog._replace_one()
        self.assertEqual(self.ed.textCursor().selectedText(), "あ2")
        self.assertEqual(self.ed.toPlainText(), "😀𠮷 い1 あ2 あ3")
        dialog._replace.setText(r"\9")
        dialog._replace_all()
        self.assertEqual(self.ed.toPlainText(), "😀𠮷 い1 あ2 あ3")
        dialog._re_cb.setChecked(False)
        dialog._search.setText("あ")
        dialog._replace_all()
        self.assertEqual(self.ed.toPlainText(), r"😀𠮷 い1 \92 \93")

    def test_read_only(self):
        self.ed.setPlainText("abc\ndef")
        self.ed.selectAll()
        self.ed.setReadOnly(True)
        dialog = n.SearchReplaceDialog(self.window, self.ed, "replace")
        dialog._search.setText("abc")
        dialog._replace_all()
        self.window._delete_newlines()
        self.window._delete_line()
        self.window._ruby_narou()
        self.assertEqual(self.ed.toPlainText(), "abc\ndef")

    def test_preview_preserves_full_refresh(self):
        preview = Mock()
        self.window._preview = preview
        self.ed.setPlainText("旧")
        self.window._force_preview_update()
        self.ed.insertPlainText("新\n")
        self.ed.insertPlainText("続")
        self.window._do_preview_update()
        preview.update_dirty_lines.assert_not_called()
        self.assertEqual(preview.set_content.call_args.args[0], "新\n続旧")
        self.window._preview = None
