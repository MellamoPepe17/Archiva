#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
if [[ -x .venv/bin/python ]]; then PY=.venv/bin/python; fi
export PYINSTALLER_CONFIG_DIR="$PWD/build/cache"
mkdir -p build dist
stage=$(mktemp -d "$PWD/build/stage.XXXXXX")
trap 'rm -rf "$stage"' EXIT
ln -s /Applications "$stage/Applications"
if [[ "${ARCHIVA_BUILD_DRY_RUN:-0}" == 1 ]]; then
  mkdir "$stage/Archiva.app"
  ls -la "$stage"
  exit 0
fi
[[ $(uname -s) == Darwin ]]
"$PY" packaging/make_icon.py
iconutil -c icns packaging/icon.iconset -o packaging/archiva.icns || "$PY" -c 'from PIL import Image; Image.open("packaging/archiva.png").save("packaging/archiva.icns")'
"$PY" -m PyInstaller --noconfirm --clean packaging/Archiva.spec
app=dist/Archiva.app
test -x "$app/Contents/MacOS/Archiva"
codesign --verify --deep --strict "$app"
ditto -c -k --keepParent --norsrc "$app" dist/Archiva-Mac.zip
ditto "$app" "$stage/Archiva.app"
dmg=dist/Archiva.dmg
if ! hdiutil create -volname Archiva -srcfolder "$stage" -ov -format UDZO "$dmg"; then
  hdiutil makehybrid -hfs -hfs-volume-name Archiva -o "$stage.dmg" "$stage"
  hdiutil convert "$stage.dmg" -format UDZO -ov -o "$dmg"
  rm -f "$stage.dmg"
fi
if [[ -n "${ARCHIVA_IDENTITY:-}" ]]; then
  codesign --force --timestamp -s "$ARCHIVA_IDENTITY" "$dmg"
  if [[ -n "${NOTARY_PROFILE:-}" ]]; then
    xcrun notarytool submit "$dmg" --keychain-profile "$NOTARY_PROFILE" --wait
    xcrun stapler staple "$dmg"
    xcrun stapler validate "$dmg"
  fi
fi
hdiutil verify "$dmg"
shasum -a 256 "$dmg"
