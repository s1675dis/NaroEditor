"""Saved manuscript counts for the project tree."""

import io
import os
import stat

from PyQt6.QtCore import QEvent, QThread, Qt, pyqtSlot
from PyQt6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip


FOLDER_ROLE = Qt.ItemDataRole.UserRole + 1


def path_key(path):
    return os.path.normcase(os.path.normpath(path))


def _read_count(path, detect_encoding, cancelled):
    # TextIOWrapper normalizes CRLF/CR as the edit control does. Count UTF-16
    # units to match QTextDocument.characterCount() minus its final separator.
    with open(path, "rb") as raw:
        sample = raw.read(65536)
        partial = bool(raw.peek(1))
        raw.seek(0)
        encoding = (detect_encoding(sample, partial=partial)
                    if b"\0" in sample or b"\x1b" in sample else "utf-8-sig")
        for attempt in range(2):
            stream = io.TextIOWrapper(raw, encoding=encoding)
            try:
                count = 0
                while chunk := stream.read(65536):
                    if cancelled():
                        raise InterruptedError
                    count += len(chunk.encode("utf-16-le")) // 2
                return count
            except UnicodeDecodeError as exc:
                if attempt or encoding != "utf-8-sig":
                    raise
                # A long ASCII preamble can precede the first Japanese character.
                encoding = detect_encoding(exc.object[exc.start:] if sample.isascii() else sample,
                                           partial=partial)
            finally:
                stream.detach()
            raw.seek(0)


class FolderScan(QThread):
    """One scan at a time. Never access the live Qt model from this thread."""

    def __init__(self, roots, excluded, cache, detect_encoding, parent):
        super().__init__(parent)
        self.roots = tuple(roots)
        self.excluded = frozenset(excluded)
        self._previous = cache
        self._detect_encoding = detect_encoding
        self.cache = {}
        self.totals = {}

    @pyqtSlot()
    def cancel(self):
        self.requestInterruption()

    @pyqtSlot()
    def shutdown(self):
        self.requestInterruption()
        self.wait()

    def run(self):
        for root in self.roots:
            if self.isInterruptionRequested():
                return
            self._scan(root)

    def _scan(self, directory):
        key = path_key(directory)
        if key in self.totals:
            return self.totals[key]
        total = 0
        incomplete = False
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if self.isInterruptionRequested():
                        return 0, True
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            # Don't recurse into Windows junctions or symbolic links.
                            info = entry.stat(follow_symlinks=False)
                            if getattr(info, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT:
                                continue
                            subtotal, partial = self._scan(entry.path)
                            total += subtotal
                            incomplete |= partial
                        elif entry.name.lower().endswith(".txt") and entry.is_file(follow_symlinks=False):
                            file_key = path_key(entry.path)
                            if file_key in self.excluded:
                                continue
                            info = entry.stat(follow_symlinks=False)
                            stamp = (info.st_mtime_ns, info.st_size)
                            cached = self._previous.get(file_key)
                            if cached is not None and cached[0] == stamp:
                                count = cached[1]
                            else:
                                count = _read_count(entry.path, self._detect_encoding,
                                                    self.isInterruptionRequested)
                            self.cache[file_key] = (stamp, count)
                            total += count
                    except (OSError, UnicodeError, LookupError):
                        incomplete = True
        except OSError:
            incomplete = True
        self.totals[key] = total, incomplete
        return total, incomplete


def count_label(name, count, incomplete, width, metrics):
    """Prefer all digits. Shorten the number before eliding the folder name."""
    marker = "※" if incomplete else ""
    suffix = f"{count}字{marker}"
    if metrics.horizontalAdvance(f"{name}  {suffix}") <= width:
        return f"{name}  {suffix}"
    if count >= 10_000:
        unit, step = ("億", 10_000_000) if count >= 99_999_500 else ("万", 1_000)
        tenths = (count + step // 2) // step
        suffix = f"{tenths // 10}.{tenths % 10}{unit}字{marker}"
    room = width - metrics.horizontalAdvance("  " + suffix)
    short = metrics.elidedText(name, Qt.TextElideMode.ElideRight, max(0, room))
    return f"{short}  {suffix}" if short else suffix


class FolderDelegate(QStyledItemDelegate):
    """Format at paint time, using the space left after the tree indentation."""

    totals = None  # None while the feature is disabled

    def paint(self, painter, option, index):
        if index.data(Qt.ItemDataRole.CheckStateRole) is None:
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        style = self.parent().style()
        box = style.subElementRect(QStyle.SubElement.SE_ItemViewItemCheckIndicator, opt, self.parent())
        # Use exactly the same text layout (including fractional space widths)
        # with and without a check. Draw only the indicator in the gutter.
        opt.rect = option.rect
        opt.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, self.parent())
        opt.rect = box
        opt.state &= ~QStyle.StateFlag.State_HasFocus
        opt.state |= (QStyle.StateFlag.State_On if opt.checkState == Qt.CheckState.Checked
                      else QStyle.StateFlag.State_Off)
        style.drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorItemViewItemCheck,
                            opt, painter, self.parent())

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        style = self.parent().style()
        if not index.data(FOLDER_ROLE):
            # Keep the original three-space file indent. Put the checkbox in
            # the existing gutter instead of shifting the filename to the right.
            option.text = "   " + option.text
            if option.rect.isValid() and option.features & QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator:
                plain = QStyleOptionViewItem(option)
                plain.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
                element = QStyle.SubElement.SE_ItemViewItemText
                original = style.subElementRect(element, plain, self.parent()).left()
                checked = style.subElementRect(element, option, self.parent()).left()
                shift = original + option.fontMetrics.horizontalAdvance("   ") - checked
                option.rect.adjust(shift, 0, 0, 0)
            return
        if self.totals is None or not option.rect.isValid():
            return
        key = path_key(index.data(Qt.ItemDataRole.UserRole))
        if key not in self.totals:
            option.text += "  …"
            return
        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, option, self.parent())
        padding = style.pixelMetric(QStyle.PixelMetric.PM_FocusFrameHMargin, option) + 1
        option.text = count_label(option.text, *self.totals[key],
                                  rect.width() - 2 * padding, option.fontMetrics)

    def helpEvent(self, event, view, option, index):
        if (event.type() == QEvent.Type.ToolTip and self.totals is not None
                and index.data(FOLDER_ROLE)):
            path = index.data(Qt.ItemDataRole.UserRole)
            result = self.totals.get(path_key(path))
            if result is not None:
                count, incomplete = result
                message = f"{path}\n{count}字"
                if incomplete:
                    message += "\n※ 読み取れなかった項目を除いた合計です。"
                QToolTip.showText(event.globalPos(), message, view)
                return True
        return super().helpEvent(event, view, option, index)
