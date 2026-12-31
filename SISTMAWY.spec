# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for SISTMAWY (Windows, onedir, windowed).

Build with build_exe.bat, or directly:
    pyinstaller --noconfirm --clean SISTMAWY.spec
Output: dist/SISTMAWY/SISTMAWY.exe  (+ _internal/ with the runtime)

Onedir (not onefile) on purpose: faster start on weak shop PCs, and the
installer copies the whole folder. User data is NOT in here -- the exe
keeps it in %LOCALAPPDATA%\\SISTMAWY (see app/paths.py), so updating or
reinstalling never touches shop data.
"""
import os
import sys

ROOT = os.path.abspath(SPECPATH)

# logo.png / SISTMAWY.ico are binary and not in the GitHub repo (text
# uploads only), so a fresh clone does not have them. Generate them
# from brand/symbol.svg geometry before Analysis looks for them.
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_assets
make_assets.ensure_assets(ROOT)

datas = [
    (os.path.join(ROOT, "assets", "logo.png"), "assets"),
    (os.path.join(ROOT, "SISTMAWY.ico"), "."),
    (os.path.join(ROOT, "logo.png"), "."),
]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=[
        # Printing is loaded through QtPrintSupport; name it so the
        # frozen build can never miss the thermal-receipt code path.
        "PySide6.QtPrintSupport",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Nothing here is imported by SISTMAWY; keeping them out shrinks
        # the download the shop has to receive.
        "tkinter",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtMultimedia",
        "PySide6.Qt3DCore",
        "PySide6.QtCharts",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SISTMAWY",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX trips antivirus false positives; not worth it.
    console=False,  # windowed: no black console behind the app
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, "SISTMAWY.ico"),
    version=os.path.join(ROOT, "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SISTMAWY",
)
