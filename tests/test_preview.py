"""End-of-document regression tests for floating and docked previews."""
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, APPDATA=home):
    import NaroEditor as n
from PyQt6.QtGui import QFontDatabase

app = n.QApplication.instance() or n.QApplication([])
app.setQuitOnLastWindowClosed(False)


class PreviewScrollTests(unittest.TestCase):
    def setUp(self):
        for fn in ("_load_cfg", "_save_cfg"):
            config = patch.object(n, fn, return_value={})
            config.start()
            self.addCleanup(config.stop)

    def preview(self, docked=False):
        if docked:
            host = n.QSplitter()
            host.addWidget(n.QWidget())
            pane = n.PreviewPane()
            pane.set_dock_mode(True)
            host.addWidget(pane)
        else:
            host = n.PreviewWindow()
            pane = host._pane
        host.setAttribute(n.Qt.WidgetAttribute.WA_DontShowOnScreen)
        host.resize(1100, 600)
        host.show()
        app.processEvents()
        self.addCleanup(host.deleteLater)
        self.addCleanup(host.close)
        return host, pane

    def assert_tail_visible(self, view, marker):
        app.processEvents()
        bar = view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)
        self.assertEqual(bar.value(), bar.maximum())
        doc = view.browser.document()
        block = doc.lastBlock()
        self.assertTrue(block.text().endswith(marker))
        rect = doc.documentLayout().blockBoundingRect(block)
        bottom = view.mapFromScene(rect.bottomLeft()).y()
        self.assertLessEqual(bottom, view.viewport().height())
        self.assertGreater(bottom, view.viewport().height() - 120)
        self.assertEqual(view.browser.verticalScrollBar().value(), 0)

    def assert_last_line_painted(self, view):
        # The final marker follows a divider. Check the pixels inside its block,
        # so a blank placeholder or a clipped proxy widget cannot pass.
        doc = view.browser.document()
        rect = doc.documentLayout().blockBoundingRect(doc.lastBlock())
        box = view.mapFromScene(rect).boundingRect()
        box.setWidth(min(box.width(), 100))
        image = view.viewport().grab(box).toImage()
        self.assertTrue(any(image.pixelColor(x, y).lightness() < 220
                            for y in range(image.height()) for x in range(image.width())))

    def test_scroll_to_last_paragraph(self):
        line = "長い文章が複数行に折り返されます。" * 8
        body = "\n".join([line, "《《強調》》|漢字《かんじ》" + line, "",
                          "[[rb:読み > よみ]]" + line] * 150 + ["───", "末尾 END"])
        for docked in (False, True):
            host, pane = self.preview(docked)
            view = pane._view
            pane.theme_changed.connect(lambda p=pane: p.set_content(body, "見出し" * 25))
            pane.set_content(body, "見出し" * 25)
            for theme_idx, theme in enumerate(n._THEME_ORDER):
                pane._theme_combo.setCurrentIndex(theme_idx)
                for zoom, (label, factor) in enumerate(view._SCALE_OPTIONS):
                    with self.subTest(docked=docked, theme=theme, scale=label):
                        bar = view.verticalScrollBar()
                        bar.setValue(0)
                        pane._zoom_idx = zoom
                        pane._apply_zoom()
                        app.processEvents()
                        maximum = bar.maximum()
                        bar.setValue(maximum // 2)
                        app.processEvents()
                        self.assertEqual(maximum, bar.maximum())
                        bar.setValue(maximum)
                        self.assert_tail_visible(view, "末尾 END")
                        # Qt's headless plugin on Windows has no fonts. Use
                        # QT_QPA_PLATFORM=windows for the additional pixel check.
                        if QFontDatabase.families():
                            self.assert_last_line_painted(view)
                        self.assertEqual(maximum, bar.maximum())
                        host.resize(1100, 500 if zoom % 2 == 0 else 600)
                        self.assert_tail_visible(view, "末尾 END")
                        self.assertEqual(view.scale_factor, factor)
            host.close()

    def test_single_wrapped_paragraph_and_zoom(self):
        _, pane = self.preview()
        view = pane._view
        pane.set_content("折り返しのある一段落です。" * 900 + "END")
        app.processEvents()
        bar = view.verticalScrollBar()
        bar.setValue(bar.maximum())
        for scale in (1.0, 0.5, 0.25, 0.75, 1.0):
            view.set_scale(scale)
            self.assert_tail_visible(view, "END")

    def test_edits_change_height_without_losing_position(self):
        _, pane = self.preview()
        view = pane._view
        bar = view.verticalScrollBar()
        body = "短い段落\n" * 80 + "末尾"
        pane.set_content(body, "題")
        app.processEvents()
        bar.setValue(bar.maximum())
        original = bar.maximum()
        self.assertFalse(pane.update_dirty_lines({12: "長くなる段落です。" * 200}, "題"))
        self.assert_tail_visible(view, "末尾")
        self.assertGreater(bar.maximum(), original)
        pane.set_content(body, "題")
        self.assert_tail_visible(view, "末尾")
        self.assertEqual(bar.maximum(), original)
        pane.set_content(body + "\n|終章《しゅうしょう》 END", "題")
        self.assert_tail_visible(view, "END")
        bar.setValue(original // 2)
        pane.set_content(body + "\n\n追記", "題")
        app.processEvents()
        self.assertEqual(bar.value(), original // 2)
        pane.set_content("短い文章", "題")
        app.processEvents()
        self.assertEqual(bar.maximum(), 0)

    def test_newlines_only_rebuild_changed_paragraphs(self):
        _, pane = self.preview(True)
        browser = pane._view.browser
        for title in ("", "題"):
            body = "長い原稿です。\n" * 200 + "最後"
            pane.set_content(body, title)
            with patch.object(browser, "_insert_lines", wraps=browser._insert_lines) as insert:
                pane.set_content(body + "\n追記", title)
                self.assertEqual(insert.call_args.args[1], ["最後", "追記"])
            for changed in ("先頭\n" + body, body, body.replace("です。", "です。\n───", 1),
                            body + "\n\n", "😀\n|漢字《かんじ》\n───\n最後", "最後", "", "\n"):
                pane.set_content(changed, title)
                reference = n.PreviewBrowser()
                reference.set_theme(pane.theme_id)
                reference.update_preview(changed, title)
                self.assertEqual(browser.toPlainText(), reference.toPlainText())
                self.assertEqual(browser._line_cache, changed.split("\n"))
                doc = browser.document()
                for i in range(doc.blockCount()):
                    actual = doc.findBlockByNumber(i).blockFormat()
                    expected = reference.document().findBlockByNumber(i).blockFormat()
                    self.assertEqual(actual.alignment(), expected.alignment())
                    self.assertEqual(actual.lineHeight(), expected.lineHeight())
                reference.deleteLater()
