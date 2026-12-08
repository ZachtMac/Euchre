# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['bundle_entry.py'],
    pathex=[],
    binaries=[],
    datas=[('C:\\Workspaces\\EuchreApp\\server\\templates', 'server\\templates'), ('C:\\Workspaces\\EuchreApp\\server\\static', 'server\\static'), ('C:\\Workspaces\\EuchreApp\\assets', 'assets'), ('C:\\Workspaces\\EuchreApp\\.venv\\Lib\\site-packages\\PySide6\\plugins\\platforms', 'PySide6\\plugins\\platforms')],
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
    name='EuchreTournament',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:\\Workspaces\\EuchreApp\\assets\\EuchreThumbnail.ico'],
)
