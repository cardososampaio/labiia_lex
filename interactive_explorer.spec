# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files


block_cipher = None
datas = [("resources/interactive_explorer", "resources/interactive_explorer")]
datas += collect_data_files("webview")
hiddenimports = ["webview.platforms.edgechromium"]

a = Analysis(
    ["scripts/interactive_explorer_worker.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "IPython", "notebook", "jupyter"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="LabiiaLexInteractive",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(Path("assets/icon.ico")) if Path("assets/icon.ico").is_file() else None,
)
