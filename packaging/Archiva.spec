# -*- mode: python ; coding: utf-8 -*-
import os, runpy
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
ICON = os.path.join(SPECPATH, "archiva.icns")
ICON = ICON if os.path.exists(ICON) else None
VERSION = runpy.run_path(os.path.join(ROOT, "organizador", "__init__.py"))["__version__"]
hiddenimports = ["AppKit", "objc", "Foundation"]

zstd = "/Library/Frameworks/Python.framework/Versions/3.14/lib/libzstd.1.5.7.dylib"
a = Analysis(
    [os.path.join(ROOT, "archiva.py")],
    pathex=[ROOT],
    binaries=[(zstd, ".")] if os.path.isfile(zstd) else [],
    datas=[
        (os.path.join(ROOT, "LICENSE"), "."),
        (os.path.join(ROOT, "THIRD_PARTY.md"), "."),
        (os.path.join(ROOT, "organizador", "assets", "fonts"),
         os.path.join("organizador", "assets", "fonts")),
    ],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Archiva",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # app de ventana, sin consola
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=os.environ.get("ARCHIVA_IDENTITY") or None,
    entitlements_file=None,
    icon=ICON,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Archiva",
)

app = BUNDLE(
    coll,
    name="Archiva.app",
    icon=ICON,
    bundle_identifier="com.archiva.app",
    info_plist={
        "CFBundleName": "Archiva",
        "CFBundleDisplayName": "Archiva",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "CFBundlePackageType": "APPL",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "14.4",
        # Cristal nativo: la ventana es translúcida a propósito.
        "NSRequiresAquaSystemAppearance": False,
    },
)
