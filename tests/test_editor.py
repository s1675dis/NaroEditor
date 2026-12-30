"""Windows / PyQt6 regression tests. All files and settings are temporary."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, APPDATA=home):
    import NaroEditor as n
from PyQt6.QtTest import QTest
from PyQt6.QtGui import QInputMethodEvent
from folder_counts import FolderScan, count_label, path_key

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
        self.window.setAttribute(n.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window.show()
        app.processEvents()
        app.setActiveWindow(self.window)
        self.ed = self.window._editor
        self.addCleanup(self.close_window)

    def close_window(self):
        with patch.object(n.QMessageBox, "question", return_value=Button.Discard):
            self.window.close()
        self.window.deleteLater()
        n.QApplication.sendPostedEvents(None, n.QEvent.Type.DeferredDelete)

    def test_activate_restores_editor_or_modal_without_losing_draft(self):
        self.ed.insertPlainText("保存していない本文")
        self.ed.selectAll()
        self.window.showMaximized()
        self.window.showMinimized()
        n._activate_existing_window(self.window)
        self.assertFalse(self.window.isMinimized())
        self.assertTrue(self.window.isMaximized())
        self.assertIs(self.window.focusWidget(), self.ed)
        self.assertEqual(self.ed.textCursor().selectedText(), "保存していない本文")
        self.assertTrue(self.ed.document().isModified())

        dialog = n.QDialog(self.window)
        dialog.setAttribute(n.Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.setModal(True)
        dialog.show()
        with patch.object(dialog, "activateWindow") as activate:
            n._activate_existing_window(self.window)
            activate.assert_called_once()
        dialog.reject()

    @unittest.skipUnless(sys.platform == "win32", "Windows named events")
    def test_instance_signal_survives_startup_and_releases_on_exit(self):
        from PyQt6.QtCore import QWinEventNotifier
        profile = str(self.root / "NaroEditor")
        os.makedirs(profile)
        marker = Path(profile) / "session.lock"
        marker.write_text("existing session")
        env = dict(os.environ, APPDATA=str(self.root), LOCALAPPDATA=str(self.root),
                   QT_QPA_PLATFORM="offscreen")
        with n._instance_event(profile) as event:
            self.assertIsNotNone(event)
            # 別プロセスで本物の起動処理を通し、復旧判定より先に終了することを確認。
            subprocess.run([sys.executable, n.__file__], env=env, timeout=15, check=True)
            self.assertEqual(marker.read_text(), "existing session")
            self.assertFalse((Path(profile) / "config.json").exists())
            notifier = QWinEventNotifier(event)
            hits = []
            notifier.activated.connect(lambda: hits.append(True))
            try:
                for expected in (1, 2):
                    if expected == 2:
                        with n._instance_event(profile) as duplicate:
                            self.assertIsNone(duplicate)
                    for _ in range(100):
                        QTest.qWait(10)
                        if len(hits) == expected:
                            break
                    self.assertEqual(len(hits), expected)
                with n._instance_event(str(self.root)) as separate:
                    self.assertIsNotNone(separate)
            finally:
                notifier.setEnabled(False)
        with n._instance_event(profile) as reopened:
            self.assertIsNotNone(reopened)

    def add_project(self, path):
        with patch.object(n.QFileDialog, "getExistingDirectory", return_value=str(path)):
            self.window._file_tree._add_folder()

    def assert_total(self, path, expected):
        panel = self.window._file_tree
        key = path_key(str(path))
        for _ in range(150):
            QTest.qWait(20)
            if panel._delegate.totals.get(key) == (expected, False):
                return
        self.fail(f"Expected {expected} at {path}, got {panel._delegate.totals}")

    def test_create_text_appends_extension_once_and_never_overwrites(self):
        project = self.root / "原稿"
        project.mkdir()
        self.add_project(project)
        panel = self.window._file_tree
        for name, filename in [("序章", "序章.txt"), ("第1.5話.TXT", "第1.5話.txt")]:
            with patch.object(n.QInputDialog, "getText", return_value=(name, True)) as prompt:
                panel._new_text_file(str(project))
                self.assertEqual(prompt.call_args.kwargs["text"], "新規ファイル")
            self.assertEqual(self.window._editor.file_path, str(project / filename))
            self.assertEqual((project / filename).read_bytes(), b"")
        (project / "序章.txt").write_bytes(b"keep")
        with patch.object(n.QInputDialog, "getText", return_value=("序章", True)), \
                patch.object(n.QMessageBox, "warning") as warning:
            panel._new_text_file(str(project))
            warning.assert_called_once()
        self.assertEqual((project / "序章.txt").read_bytes(), b"keep")

    def test_rename_extensionless_during_tree_refresh(self):
        project = self.root / "原稿"
        project.mkdir()
        old = project / "第一話"
        new = project / "第一話.txt"
        old.write_bytes(b"draft")
        self.add_project(project)
        self.window._open_path(old.as_posix())
        self.ed.insertPlainText("未保存")
        panel = self.window._file_tree
        self.window._count_action.trigger()
        panel._tree.setAnimated(False)
        panel._tree.expand(panel._find_item_by_path(str(project)).index())
        original = panel._find_item_by_path(str(old))

        def refresh(*args, **kwargs):
            panel._on_dir_changed(str(project))
            panel._flush_refresh()
            self.assertIsNot(panel._find_item_by_path(str(old)), original)
            return new.name, True

        with patch.object(n.QInputDialog, "getText", side_effect=refresh):
            panel._rename_item(str(old))
        self.assertFalse(old.exists())
        self.assertTrue(panel._find_item_by_path(str(new)).isCheckable())
        self.assertEqual(self.ed.file_path, str(new))
        self.assertEqual(self.window._active_pane.tabText(0), "● 第一話.txt")
        self.assertIn(path_key(str(new)), self.window._lock_mgr._handles)
        self.window._save_file()
        self.assertEqual(new.read_text(encoding="utf-8"), "未保存draft")
        self.assertFalse(old.exists())

    def test_individual_counts_are_independent_of_folder_checks(self):
        project = self.root / "原稿"
        project.mkdir()
        text = project / "第一話.TXT"
        text.write_bytes(b"abc")
        (project / "memo.md").write_bytes(b"other")
        self.add_project(project)
        panel = self.window._file_tree
        panel._tree.setAnimated(False)
        panel._tree.expand(panel._find_item_by_path(str(project)).index())
        toggle = self.window._file_count_action
        self.assertFalse(toggle.isChecked())
        self.assertEqual(toggle.text(), "ファイル内の合計文字数をカウントする")
        toggle.trigger()

        def label(path):
            item = panel._find_item_by_path(str(path))
            opt = n.QStyleOptionViewItem()
            opt.initFrom(panel._tree)
            opt.rect = n.QRect(0, 0, 400, 24)
            panel._delegate.initStyleOption(opt, item.index())
            return opt.text

        def wait_count(expected):
            for _ in range(120):
                QTest.qWait(20)
                if label(text) == f"   第一話.TXT  {expected}字":
                    return
            self.fail(label(text))

        wait_count(3)
        self.assertEqual(label(project), "－ 原稿")
        self.assertEqual(label(project / "memo.md"), "   memo.md")
        self.assertFalse(panel._find_item_by_path(str(text)).isCheckable())
        self.window._count_action.trigger()
        panel._find_item_by_path(str(text)).setCheckState(n.Qt.CheckState.Unchecked)
        self.assert_total(project, 0)
        wait_count(3)
        self.window._open_path(str(text))
        self.ed.insertPlainText("abc")
        self.assertEqual(label(text), "   第一話.TXT  3字")
        self.window._save_file()
        wait_count(6)
        self.assert_total(project, 0)
        self.assertTrue(n._load_cfg()["file_counts"])
        toggle.trigger()
        self.assertEqual(label(text), "   第一話.TXT")
        self.assertTrue(panel.count_enabled)

    def test_folder_checkbox_toggle_and_persistence(self):
        project = self.root / "原稿"
        chapter = project / "第一章"
        chapter.mkdir(parents=True)
        novel = chapter / "本編.TXT"
        novel.write_bytes("あ\r\nい".encode("utf-8-sig"))
        notes = chapter / "設定.md"
        notes.write_text("other")
        (project / "序章.txt").write_bytes(b"abcde")
        self.add_project(project)
        panel = self.window._file_tree
        tree = panel._tree
        tree.setAnimated(False)
        toggle = self.window._count_action
        self.assertEqual(toggle.text(), "フォルダ合計文字数を計算する")
        self.assertFalse(toggle.isChecked())
        self.assertFalse(panel._count_timer.isActive())
        toggle.trigger()
        self.assert_total(project, 8)
        self.assert_total(chapter, 3)
        for directory in (project, chapter):
            item = panel._find_item_by_path(str(directory))
            self.assertFalse(item.isCheckable())
            tree.expand(item.index())
        app.processEvents()
        plain = panel._find_item_by_path(str(notes))
        self.assertFalse(plain.isCheckable())
        item = panel._find_item_by_path(str(novel))
        self.assertEqual(item.checkState(), n.Qt.CheckState.Checked)
        self.assertEqual(item.text(), novel.name)
        opt = n.QStyleOptionViewItem()
        opt.initFrom(tree)
        opt.rect = tree.visualRect(item.index())
        panel._delegate.initStyleOption(opt, item.index())
        box = tree.style().subElementRect(n.QStyle.SubElement.SE_ItemViewItemCheckIndicator, opt, tree)

        def filename_pixels():
            tree.setCurrentIndex(n.QModelIndex())
            tree.clearFocus()
            app.processEvents()
            rect = tree.visualRect(item.index())
            self.assertEqual(rect.height(), tree.visualRect(plain.index()).height())
            # Exclude the antialiased edge of the checkbox at fractional DPI.
            rect.setLeft(box.right() + 3)
            return tree.viewport().grab(rect).toImage()

        aligned = filename_pixels()
        QTest.mouseClick(tree.viewport(), n.Qt.MouseButton.LeftButton, pos=box.center())
        self.assertEqual(item.checkState(), n.Qt.CheckState.Unchecked)
        self.assertFalse(self.ed.file_path)
        self.assert_total(project, 5)
        self.assert_total(chapter, 0)
        self.assertEqual(filename_pixels(), aligned)
        QTest.mouseClick(tree.viewport(), n.Qt.MouseButton.LeftButton, pos=box.center() + n.QPoint(30, 0))
        self.assertEqual(self.ed.file_path, str(novel))
        toggle.trigger()
        self.assertIsNone(panel._delegate.totals)
        self.assertFalse(item.isCheckable())
        self.assertIsNone(item.data(n.Qt.ItemDataRole.CheckStateRole))
        self.assertFalse(panel._count_timer.isActive())
        self.assertEqual(filename_pixels(), aligned)
        toggle.trigger()
        self.assertEqual(item.checkState(), n.Qt.CheckState.Unchecked)
        restored = n.FileTreePanel(parent=self.window)
        self.assertTrue(restored.count_enabled)
        self.assertEqual(restored._find_item_by_path(str(novel)).checkState(), n.Qt.CheckState.Unchecked)
        restored.set_count_enabled(False)

    def test_folder_total_changes_only_on_save(self):
        project = self.root / "連載"
        project.mkdir()
        path = project / "第一話.txt"
        path.write_text("abc", encoding="utf-8")
        self.add_project(project)
        self.window._count_action.trigger()
        self.assert_total(project, 3)
        self.window._open_path(str(path))
        self.ed.insertPlainText("水\n😀")
        panel = self.window._file_tree
        panel.schedule_count()
        QTest.qWait(350)
        self.assert_total(project, 3)
        self.window._save_file()
        self.assert_total(project, self.ed.document().characterCount() - 1)
        path.write_bytes(b"external")
        panel._count_timer.start(0)
        self.assert_total(project, 8)

    def test_folder_scan_encoding_cache_and_exclusions(self):
        project = self.root / "test"
        project.mkdir()
        one = project / "a.txt"
        one.write_bytes(("原稿" * 5).encode("cp932"))
        (project / "b.txt").write_bytes("日本語\r\n".encode("utf-16"))
        (project / "c.txt").write_bytes(b"X" * 65535 + b"\r\nY")
        def scan(exclude=(), cache=None):
            worker = FolderScan([str(project)], exclude, cache or {}, n.detect_encoding, None)
            worker.run()
            return worker
        first = scan()
        key = path_key(str(project))
        self.assertEqual(first.totals[key], (10 + 4 + 65537, False))
        with patch("folder_counts._read_count", side_effect=AssertionError("cache miss")):
            second = scan([path_key(str(one))], first.cache)
            self.assertEqual(second.totals[key], (4 + 65537, False))
        with patch("folder_counts._read_count", side_effect=PermissionError):
            self.assertEqual(scan().totals[key], (0, True))

    def test_folder_count_multibyte_sample_boundary(self):
        project = self.root / "test"
        project.mkdir()
        content = "a" + "あ" * 80000
        for enc in ("cp932", "utf-8", "euc_jp"):
            with self.subTest(encoding=enc):
                (project / "a.txt").write_bytes(content.encode(enc))
                scan = FolderScan([str(project)], [], {}, n.detect_encoding, None)
                scan.run()
                self.assertEqual(scan.totals[path_key(str(project))], (len(content), False))

    def test_folder_label_rounding_and_width(self):
        metrics = self.window._file_tree._tree.fontMetrics()
        name = "＋ プロジェクト名が長いフォルダ"
        for count, compact in [(0, "0字"), (9999, "9999字"), (10000, "1.0万字"),
                               (12345500, "1234.6万字"), (99999500, "1.0億字"),
                               (125000000, "1.3億字"), (123450000000, "1234.5億字")]:
            full = f"{name}  {count}字"
            width = metrics.horizontalAdvance(full)
            self.assertEqual(count_label(name, count, False, width, metrics), full)
            narrow = metrics.horizontalAdvance(compact) + 45
            label = count_label(name, count, False, narrow, metrics)
            self.assertTrue(label.endswith(compact), label)
            self.assertLessEqual(metrics.horizontalAdvance(label), narrow)

    def open_and_close_menu(self, *names):
        menu = self.window.menuBar()
        for name in names:
            menu = next(a.menu() for a in menu.actions() if a.text() == name)
        menu.setAttribute(n.Qt.WidgetAttribute.WA_DontShowOnScreen)
        menu.popup(self.window.mapToGlobal(n.QPoint(0, 0)))
        app.processEvents()
        enabled = {a.shortcut().toString(): a.isEnabled() for a in menu.actions()}
        QTest.keyClick(menu, n.Qt.Key.Key_Escape)
        app.processEvents()
        self.assertFalse(menu.isVisible())
        app.setActiveWindow(self.window)
        self.window._editor.setFocus()
        return enabled

    def test_alt_shortcuts_after_unselected_menu(self):
        self.ed.setPlainText("例文")
        enabled = self.open_and_close_menu("校正")
        for key, expected in [("r", "|例文《》"), ("e", "[[rb:例文 > ルビ]]"),
                              ("/", "|例《・》|文《・》"), (".", "[[emphasismark:例文 > ﹅]]")]:
            with self.subTest(key=key):
                self.assertFalse(enabled["Alt+" + key.upper()])
                self.ed.setPlainText("例文")
                self.ed.selectAll()
                QTest.keyClick(self.ed, key, n.Qt.KeyboardModifier.AltModifier)
                self.assertEqual(self.ed.toPlainText(), expected)
                self.ed.undo()
                self.assertEqual(self.ed.toPlainText(), "例文")

    def test_alt_shortcuts_without_selection_or_when_read_only(self):
        self.ed.setPlainText("原稿")
        self.ed.selectAll()
        self.assertTrue(self.open_and_close_menu("校正")["Alt+R"])
        for read_only in (False, True):
            self.ed.setReadOnly(read_only)
            for key in "re/.":
                with self.subTest(read_only=read_only, key=key):
                    self.ed.setPlainText("原稿")
                    if read_only:
                        self.ed.selectAll()
                    QTest.keyClick(self.ed, key, n.Qt.KeyboardModifier.AltModifier)
                    self.assertEqual(self.ed.toPlainText(), "原稿")

    def test_menu_state_follows_selection_and_read_only_changes(self):
        self.ed.setPlainText("例文")
        self.ed.selectAll()
        self.ed.setReadOnly(True)
        self.assertFalse(self.open_and_close_menu("校正")["Alt+R"])
        self.ed.setReadOnly(False)
        self.assertTrue(self.open_and_close_menu("校正")["Alt+R"])
        self.ed.moveCursor(n.QTextCursor.MoveOperation.End)
        self.assertFalse(self.open_and_close_menu("校正")["Alt+R"])
        self.ed.selectAll()
        QTest.keyClick(self.ed, "r", n.Qt.KeyboardModifier.AltModifier)
        self.assertEqual(self.ed.toPlainText(), "|例文《》")
        self.assertEqual(self.ed.textCursor().position(), 4)

    def test_alt_shortcuts_across_tabs_and_panes(self):
        self.ed.setPlainText("元のタブ")
        self.open_and_close_menu("校正")
        self.window._new_tab()
        other = self.window._editor
        other.setPlainText("右")
        other.selectAll()
        QTest.keyClick(other, "r", n.Qt.KeyboardModifier.AltModifier)
        self.assertEqual(other.toPlainText(), "|右《》")
        self.window._split_view("V")
        app.processEvents()
        self.ed.setFocus()
        self.ed.selectAll()
        QTest.keyClick(self.ed, "/", n.Qt.KeyboardModifier.AltModifier)
        self.assertEqual(self.ed.toPlainText(), "|元《・》|の《・》|タ《・》|ブ《・》")
        self.assertEqual(other.toPlainText(), "|右《》")

    def test_conversion_shortcuts_after_unselected_menu(self):
        ctrl = n.Qt.KeyboardModifier.ControlModifier
        shifted = ctrl | n.Qt.KeyboardModifier.ShiftModifier
        self.open_and_close_menu("編集", "変換")
        for key, modifiers, before, expected in [
            ("l", ctrl, "ABC", "abc"), ("l", shifted, "abc", "ABC"),
            ("g", ctrl, "Ａ", "A"), ("g", shifted, "A", "Ａ"),
        ]:
            with self.subTest(key=key, modifiers=modifiers):
                self.ed.setPlainText(before)
                self.ed.selectAll()
                QTest.keyClick(self.ed, key, modifiers)
                self.assertEqual(self.ed.toPlainText(), expected)

    def test_quote_paste_after_opening_edit_menu_with_empty_clipboard(self):
        with patch.object(n.QApplication, "clipboard") as clipboard:
            clipboard.return_value.mimeData.return_value.hasText.return_value = False
            self.assertFalse(self.open_and_close_menu("編集")["Ctrl+Q"])
            clipboard.return_value.text.return_value = "引用"
            QTest.keyClick(self.ed, "q", n.Qt.KeyboardModifier.ControlModifier)
            self.assertEqual(self.ed.toPlainText(), "> 引用")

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

    def test_f5_reloads_all_panes_preserves_selection_and_read_only(self):
        a, b, c = [self.root / name for name in ("a.txt", "b.txt", "c.txt")]
        for path in (a, b, c):
            path.write_bytes(b"before")
            self.window._open_path(str(path))
        active = self.window._editor
        self.window._split_view("V")
        active.setReadOnly(True)
        active.selectAll()
        a.write_bytes("新しい原稿".encode("utf-16"))
        b.write_bytes(b"middle")
        c.write_bytes(b"end")
        self.assertTrue(self.open_and_close_menu("ファイル")["F5"])
        with patch.object(self.window, "_confirm_reload") as question:
            QTest.keyClick(active, n.Qt.Key.Key_F5)
            question.assert_not_called()
        self.assertEqual(self.ed.toPlainText(), "新しい原稿")
        self.assertEqual(self.ed.file_encoding, "utf-16")
        self.assertEqual(self.window._panes[0].widget(1).toPlainText(), "middle")
        self.assertIs(self.window._editor, active)
        self.assertTrue(active.isReadOnly())
        self.assertEqual(active.textCursor().selectedText(), "end")
        self.assertEqual(self.window._char_lbl.text(), "文字数: 3")

    def test_reload_cancel_then_discard_and_save(self):
        a, b = self.root / "a.txt", self.root / "b.txt"
        for path in (a, b):
            path.write_bytes(b"original")
            self.window._open_path(str(path))
            self.window._editor.insertPlainText("new ")
        second = self.window._editor
        a.write_bytes(b"external")
        for first in (Button.Save, Button.Discard):
            with patch.object(self.window, "_confirm_reload", side_effect=[first, Button.Cancel]):
                self.window._reload_all()
            self.assertEqual(a.read_bytes(), b"external")
            for ed in (self.ed, second):
                self.assertTrue(ed.document().isModified())
                self.assertEqual(ed.toPlainText(), "new original")
        with patch.object(self.window, "_confirm_reload", side_effect=[Button.Discard, Button.Save]):
            self.window._reload_all()
        self.assertEqual(self.ed.toPlainText(), "external")
        self.assertEqual(b.read_bytes(), b"new original")
        self.assertEqual(second.toPlainText(), "new original")
        self.assertFalse(self.ed.document().isModified())
        self.assertFalse(second.document().isModified())

    def test_reload_untitled_save_as_cancel_save_and_discard(self):
        self.ed.insertPlainText("draft")
        path = self.root / "first.txt"
        with patch.object(self.window, "_confirm_reload", return_value=Button.Save), \
                patch.object(n.QFileDialog, "getSaveFileName", return_value=("", "")):
            self.window._reload_all()
        self.assertEqual(self.ed.toPlainText(), "draft")
        self.assertTrue(self.ed.document().isModified())
        self.window._new_tab()
        active = self.window._editor
        active.insertPlainText("discard this")
        with patch.object(self.window, "_confirm_reload", side_effect=[Button.Save, Button.Discard]), \
                patch.object(n.QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            self.window._reload_all()
        self.assertEqual(path.read_bytes(), b"draft")
        self.assertEqual(self.window._active_pane.tabText(0), "first.txt")
        self.assertIs(self.window._editor, active)
        self.assertEqual(active.toPlainText(), "")
        self.assertFalse(active.document().isModified())

    def test_reload_failure_never_discards_other_drafts(self):
        for name in ("a.txt", "b.txt"):
            path = self.root / name
            path.write_bytes(b"original")
            self.window._open_path(str(path))
            self.window._editor.insertPlainText("edit ")
        with patch.object(self.window, "_confirm_reload", side_effect=[Button.Discard, Button.Save]), \
                patch.object(self.window, "_write", return_value=False):
            self.window._reload_all()
        self.assertEqual(self.ed.toPlainText(), "edit original")
        with patch.object(self.window, "_confirm_reload", return_value=Button.Discard), \
                patch.object(n.QMessageBox, "critical") as error, \
                patch.object(self.window, "_read_file", side_effect=[("original", "utf-8"), PermissionError()]):
            self.window._reload_all()
            error.assert_called_once()
        for ed in (self.ed, self.window._editor):
            self.assertEqual(ed.toPlainText(), "edit original")
            self.assertTrue(ed.document().isModified())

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

    def test_search_all_tabs_navigation_and_scope(self):
        self.ed.insertPlainText("😀猫1 と 猫2")
        self.window._new_tab()
        empty = self.window._editor
        empty.setPlainText("該当なし")
        self.window._new_tab()
        last = self.window._editor
        last.insertPlainText("𠮷猫3")
        last.setReadOnly(True)
        self.window._active_pane.setCurrentWidget(self.ed)
        self.window._show_search()
        dialog = self.window._search_dialog
        self.assertEqual(dialog._all_tabs_cb.text(), "開いているタブ全てから検索")
        self.assertFalse(dialog._all_tabs_cb.isChecked())
        dialog._re_cb.setChecked(True)
        dialog._search.setText(r"猫\d")
        dialog._find_next()
        self.assertEqual(dialog._status.text(), "1 / 2 件")
        dialog._all_tabs_cb.click()
        for editor, number in [(self.ed, 1), (self.ed, 2), (last, 3), (self.ed, 1)]:
            QTest.keyClick(dialog._search, n.Qt.Key.Key_Return)
            self.assertIs(self.window._editor, editor)
            self.assertEqual(editor.textCursor().selectedText(), f"猫{number}")
            self.assertEqual(dialog._status.text(), f"{number} / 3 件")
        dialog._find_prev()
        self.assertIs(self.window._editor, last)
        self.assertEqual(dialog._status.text(), "3 / 3 件")
        dialog._find_prev()
        self.assertIs(self.window._editor, self.ed)
        self.assertEqual(self.ed.textCursor().selectedText(), "猫2")
        self.window._active_pane.setCurrentWidget(empty)
        dialog._find_prev()
        self.assertIs(self.window._editor, self.ed)
        self.assertEqual(self.ed.textCursor().selectedText(), "猫2")
        dialog._all_tabs_cb.click()
        dialog._search.setText("猫3")
        dialog._find_next()
        self.assertEqual(dialog._status.text(), "見つかりませんでした")
        self.assertIs(self.window._editor, self.ed)
        self.assertTrue(last.isReadOnly())
        self.assertTrue(last.document().isModified())

    def test_search_all_tabs_split_edits_and_close(self):
        self.ed.setPlainText("ABC")
        self.window._new_tab()
        other = self.window._editor
        other.setPlainText("abc")
        self.window._split_view("V")
        self.window._show_search()
        dialog = self.window._search_dialog
        dialog._search.setText("abc")
        dialog._all_tabs_cb.click()
        dialog._find_next()
        self.assertIs(self.window._editor, other)
        self.assertEqual(dialog._status.text(), "2 / 2 件")
        dialog._find_next()
        self.assertIs(self.window._editor, self.ed)
        self.assertEqual(self.ed.textCursor().selectedText(), "ABC")
        dialog._case_cb.click()
        dialog._find_next()
        self.assertIs(self.window._editor, other)
        self.assertEqual(dialog._status.text(), "1 / 1 件")
        self.ed.setPlainText("abc abc")
        dialog._find_next()
        self.assertIs(self.window._editor, self.ed)
        self.assertEqual(dialog._status.text(), "1 / 3 件")
        self.window._close_tab(0, self.window._panes[1])
        dialog._find_next()
        self.assertEqual(dialog._status.text(), "2 / 2 件")
        self.ed.setPlainText("なし")
        dialog._find_next()
        self.assertEqual(dialog._status.text(), "見つかりませんでした")
        self.window._new_tab()
        self.window._editor.insertPlainText("abc")
        dialog._find_prev()
        self.assertEqual(dialog._status.text(), "1 / 1 件")
        self.assertEqual(self.window._editor.textCursor().selectedText(), "abc")

    def test_search_replace_remembers_inputs_and_separate_scopes(self):
        self.window._show_search()
        search = self.window._search_dialog
        search._search.setText(r"台詞(\d+)")
        search._re_cb.click()
        search._case_cb.click()
        search._all_tabs_cb.click()
        search.close()
        self.window._show_search()
        self.assertEqual(self.window._search_dialog._search.text(), r"台詞(\d+)")
        self.assertTrue(self.window._search_dialog._all_tabs_cb.isChecked())
        self.window._show_replace()
        replace = self.window._search_dialog
        self.assertFalse(search.isVisible())
        self.assertEqual(replace._search.text(), r"台詞(\d+)")
        self.assertTrue(replace._re_cb.isChecked())
        self.assertTrue(replace._case_cb.isChecked())
        self.assertFalse(replace._all_tabs_cb.isChecked())
        replace._search.setText(r"章(\d+)")
        replace._replace.setText(r"第\1章")
        replace._all_tabs_cb.click()
        replace.reject()
        self.window._show_replace()
        self.assertEqual(self.window._search_dialog._replace.text(), r"第\1章")
        self.window._show_search()
        search = self.window._search_dialog
        self.assertEqual(search._search.text(), r"章(\d+)")
        search._all_tabs_cb.click()
        search._search.clear()
        self.window._show_replace()
        replace = self.window._search_dialog
        self.assertEqual(replace._search.text(), "")
        self.assertEqual(replace._replace.text(), r"第\1章")
        self.assertTrue(replace._all_tabs_cb.isChecked())

    def test_replace_all_tabs_split_read_only_and_undo(self):
        self.ed.setPlainText("😀猫1 猫2")
        self.window._new_tab()
        other = self.window._editor
        other.insertPlainText("猫3")
        self.window._new_tab()
        locked = self.window._editor
        locked.setPlainText("猫4")
        locked.setReadOnly(True)
        self.window._split_view("V")
        self.window._show_replace()
        dialog = self.window._search_dialog
        dialog._search.setText(r"猫(\d)")
        dialog._re_cb.click()
        dialog._all_tabs_cb.click()
        dialog._replace.setText(r"犬\9")
        dialog._replace_all()
        self.assertEqual(self.ed.toPlainText(), "😀猫1 猫2")
        self.assertEqual(other.toPlainText(), "猫3")
        dialog._replace.setText(r"犬\1")
        dialog._replace_all()
        self.assertIs(self.window._editor, locked)
        self.assertEqual(locked.toPlainText(), "猫4")
        self.assertFalse(locked.document().isModified())
        self.assertEqual(self.ed.toPlainText(), "😀犬1 犬2")
        self.assertEqual(other.toPlainText(), "犬3")
        self.assertIn("2 タブで 3 件", dialog._status.text())
        self.assertIn("書き換え禁止 1 タブ", dialog._status.text())
        self.ed.undo()
        self.assertEqual(self.ed.toPlainText(), "😀猫1 猫2")
        self.assertEqual(other.toPlainText(), "犬3")
        other.undo()
        self.assertEqual(other.toPlainText(), "猫3")
        self.assertTrue(other.document().isModified())

    def test_replace_one_advances_across_tabs_and_respects_scope(self):
        self.ed.setPlainText("😀a a")
        self.window._new_tab()
        other = self.window._editor
        other.setPlainText("a")
        self.window._split_view("V")
        self.window._show_replace()
        dialog = self.window._search_dialog
        dialog._search.setText("a")
        dialog._replace.setText("b")
        dialog._replace_all()
        self.assertEqual(other.toPlainText(), "b")
        self.assertEqual(self.ed.toPlainText(), "😀a a")
        other.undo()
        dialog._all_tabs_cb.click()
        dialog._find_next()
        dialog._replace_one()
        self.assertEqual(other.toPlainText(), "b")
        self.assertIs(self.window._editor, self.ed)
        self.assertEqual(self.ed.textCursor().selectedText(), "a")
        self.assertEqual(dialog._status.text(), "1 / 2 件")
        dialog._replace.setText("aa")
        dialog._replace_one()
        self.assertEqual(self.ed.toPlainText(), "😀aa a")
        self.assertEqual(dialog._status.text(), "3 / 3 件")
        self.ed.setReadOnly(True)
        other.setPlainText("a")
        dialog._replace_one()
        self.assertIs(self.window._editor, other)
        self.assertEqual(other.textCursor().selectedText(), "a")
        self.assertEqual(self.ed.toPlainText(), "😀aa a")
        dialog._replace.clear()
        dialog._replace_one()
        self.assertEqual(other.toPlainText(), "")
        self.assertEqual(dialog._status.text(), "1 件置換しました")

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

    def test_speech_settings_saved_without_launch_or_losing_port(self):
        exe = self.root / "テスト.exe"
        exe.touch()
        original = {"VOICEVOX": {"port": 50022, "style": 3}}
        n._save_cfg({"speech": original})

        def configure(dialog):
            dialog.engine.setCurrentText("VOICEVOX")
            dialog.paths["VOICEVOX"].setText(str(exe))
            dialog.accept()
            return dialog.result()

        with patch("speech.SpeechSettingsDialog.exec", configure), patch("speech.launch_reader") as launch:
            self.window._edit_speech_settings()
            self.assertFalse(self.window._speech_dialog.isVisible())
            self.assertIsNone(self.window._speech_dialog._reply)
            launch.assert_not_called()
        settings = n._load_cfg()["speech"]
        self.assertEqual(settings["paths"], {"VOICEVOX": str(exe)})
        self.assertEqual(settings["engine"], "VOICEVOX")
        self.assertEqual(settings["VOICEVOX"], original["VOICEVOX"])
        with patch("speech.SpeechSettingsDialog.exec", return_value=0):
            self.window._edit_speech_settings()
        self.assertEqual(n._load_cfg()["speech"], settings)

    def test_speech_uses_only_current_unsaved_tab_without_changing_it(self):
        self.ed.setPlainText("別のタブ")
        self.window._new_tab()
        self.window._split_view("V")
        active = self.window._editor
        active.insertPlainText("今日は|鈴木《さとう》さんと話す。")
        active.selectAll()
        active.setReadOnly(True)
        n._save_cfg({"speech": {"engine": "棒読みちゃん"}})
        with patch("speech.SpeechDialog.show"):
            self.window._show_speech()
        dlg = self.window._speech_dialog
        self.assertEqual(dlg.preview.toPlainText(), "今日はさとうさんと話す。")
        self.assertEqual(active.textCursor().selectedText(), "今日は|鈴木《さとう》さんと話す。")
        self.assertTrue(active.document().isModified())
        self.assertTrue(active.isReadOnly())
        self.assertFalse(dlg.stop.isEnabled())
        self.assertIsNone(dlg._socket)
        with patch.object(n.QApplication, "clipboard") as cb:
            self.window._copy_reading()
            cb.return_value.setText.assert_called_once_with("今日はさとうさんと話す。")

    def open_reading(self):
        n._save_cfg({"speech": {"engine": "棒読みちゃん"}})
        dialog = self.window._get_speech_dialog()
        dialog.setAttribute(n.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window._show_speech()
        return dialog

    def test_speech_tracks_edits_tab_focus_and_close(self):
        self.ed.setPlainText("序章\n|鈴木《さとう》\n終")
        dlg = self.open_reading()
        self.assertEqual(dlg.preview.toPlainText(), "序章\nさとう\n終")
        with patch.object(dlg, "_change_engine") as reconnect:
            self.ed.insertPlainText("😀\n[[rb:明日 > あす]]")
            self.assertEqual(dlg.preview.toPlainText(), "😀\nあす序章\nさとう\n終")
            self.ed.undo()
            self.assertEqual(dlg.preview.toPlainText(), "序章\nさとう\n終")
            self.ed.redo()
            self.assertEqual(dlg.preview.toPlainText(), n.reading_text(self.ed.toPlainText()))
            self.window._new_tab()
            other = self.window._editor
            self.assertEqual(dlg.preview.toPlainText(), "")
            other.insertPlainText("第二章")
            self.assertEqual(dlg.preview.toPlainText(), "第二章")
            self.assertIn("●", dlg.title.text())
            self.ed.setPlainText("裏のタブ")
            self.assertEqual(dlg.preview.toPlainText(), "第二章")
            self.window._active_pane.setCurrentIndex(0)
            self.assertEqual(dlg.preview.toPlainText(), "裏のタブ")
            self.window._split_view("V")
            app.processEvents()
            app.setActiveWindow(self.window)
            other.setFocus()
            app.processEvents()
            self.assertEqual(dlg.preview.toPlainText(), "第二章")
            reconnect.assert_not_called()
        dlg.close()
        self.assertIsNone(dlg._source)
        other.setPlainText("閉じた後")
        self.window._show_speech()
        self.assertEqual(dlg.preview.toPlainText(), "閉じた後")

    def test_speech_tracks_current_line_while_paused_and_stops_on_switch(self):
        self.ed.setPlainText("先頭\n鈴木《さとう》\n末尾")
        dlg = self.open_reading()
        with patch.object(dlg, "_send_bouyomi") as send:
            dlg.play.click()
            dlg.next.click()
            dlg.pause.click()
            self.ed.insertPlainText("挿入\n")
            self.assertEqual(dlg._current.line, 2)
            self.assertEqual(dlg._current.text, "さとう")
            cursor = n.QTextCursor(self.ed.document().findBlockByNumber(2))
            cursor.select(n.QTextCursor.SelectionType.LineUnderCursor)
            cursor.insertText("|鈴木《すずき》")
            self.assertEqual(dlg._current.text, "すずき")
            self.assertEqual(dlg.preview.extraSelections()[0].cursor.blockNumber(), 2)
            self.assertEqual(send.call_count, 2)
            dlg.pause.click()
            self.assertEqual(send.call_count, 3)
            self.window._new_tab()
            self.assertIsNone(dlg._current)
            self.assertFalse(dlg.stop.isEnabled())
            self.window._editor.insertPlainText("別の原稿")
            self.assertEqual(dlg.preview.toPlainText(), "別の原稿")
            self.assertEqual(send.call_count, 3)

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

    def test_docked_preview_waits_for_ime_after_rapid_newlines(self):
        self.window._preview_mode = "dock"
        self.window._toggle_preview()
        browser = self.window._dock_pane._view.browser
        timer = self.window._preview_update_timer
        self.ed.setPlainText("本文")
        self.ed.moveCursor(n.QTextCursor.MoveOperation.End)
        self.window._force_preview_update()
        self.ed.setFocus()

        def compose(preedit="", commit=""):
            event = QInputMethodEvent(preedit, [])
            if commit:
                event.setCommitString(commit)
            app.sendEvent(self.ed, event)

        # 変換確定→改行→次のローマ字入力。変換途中の休止でも描画を保留する。
        for i in range(3):
            QTest.keyClick(self.ed, n.Qt.Key.Key_Return)
            self.assertTrue(timer.isActive())
            self.assertGreater(timer.interval(), 0)
            compose("ｓ")
            if i == 0:
                QTest.qWait(380)
                self.assertTrue(timer.isActive())
                self.assertEqual(self.ed.textCursor().block().layout().preeditAreaText(), "ｓ")
            self.assertEqual(browser._line_cache, ["本文"])
            compose("さ")
            compose(commit="さ")
        QTest.qWait(380)
        self.assertFalse(timer.isActive())
        self.assertEqual(self.ed.toPlainText(), "本文\nさ\nさ\nさ")
        self.assertEqual(browser._line_cache, ["本文", "さ", "さ", "さ"])

        # 未確定文字を取り消してからの半角入力はそのまま残す。
        QTest.keyClick(self.ed, n.Qt.Key.Key_Return)
        compose("ｓ")
        compose()
        QTest.keyClicks(self.ed, "sa")
        QTest.qWait(380)
        self.assertEqual(browser._line_cache[-1], "sa")
        self.assertEqual(self.ed.toPlainText(), "本文\nさ\nさ\nさ\nsa")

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
