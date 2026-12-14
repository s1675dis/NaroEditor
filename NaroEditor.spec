# -*- mode: python ; coding: utf-8 -*-
import re
from pathlib import Path
from PyInstaller.utils.win32 import versioninfo as vi

# Importing the GUI module here would create the user's application directories.
source = (Path(SPECPATH) / "NaroEditor.py").read_text(encoding="utf-8")
version = re.search(r'^APP_VERSION = "(\d+\.\d+\.\d+)"$', source, re.M).group(1)
numbers = tuple(map(int, version.split("."))) + (0,)
resource = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        vi.StringFileInfo([vi.StringTable("041104B0", [
            vi.StringStruct("FileDescription", "NaroEditor"),
            vi.StringStruct("ProductName", "NaroEditor"),
            vi.StringStruct("FileVersion", version),
            vi.StringStruct("ProductVersion", version),
        ])]),
        vi.VarFileInfo([vi.VarStruct("Translation", [0x0411, 1200])]),
    ],
)

a = Analysis(
    ['NaroEditor.py'],
    pathex=[],
    binaries=[],
    datas=[('NaroEditor.ico', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='NaroEditor',
    version=resource,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir='%APPDATA%\\NaroEditor\\runtime',
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['NaroEditor.ico'],
)
