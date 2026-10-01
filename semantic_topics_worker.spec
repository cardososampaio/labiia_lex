# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules


block_cipher = None
st_data, st_binaries, st_hidden = collect_all("sentence_transformers")
torch_data, torch_binaries, torch_hidden = collect_all("torch")
a = Analysis(
    ["scripts/embedding_topics_worker.py"],
    pathex=["."],
    binaries=st_binaries + torch_binaries,
    datas=st_data + torch_data,
    hiddenimports=(st_hidden + torch_hidden + collect_submodules("sklearn") + [
        "threadpoolctl", "src.analysis.embedding_topics", "src.analysis.interactive_explorer",
    ]),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "IPython", "notebook", "jupyter", "torchvision", "torchaudio"],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LabiiaLexEmbeddings",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=False, name="LabiiaLexEmbeddings")
