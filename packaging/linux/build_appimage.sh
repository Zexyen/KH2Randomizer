#!/usr/bin/env bash
# Builds KH2.Randomizer-x86_64.AppImage from the repo root.
#
# Requirements:
#   - A Python environment with requirements.txt installed (default: .venv in the
#     repo root; override with PYTHON=/path/to/python)
#   - extracted_data.zip present in the repo root (same as the Windows build)
#   - The keyhole command present in the repo root (see the README)
#   - Qt's X11 libraries (see "Install Qt's X11 libraries" in
#     .github/workflows/build-appimage.yml for the Debian/Ubuntu packages)
#   - appimagetool on PATH (downloaded automatically if missing)
#
# For maximum compatibility, run the build on the oldest distro you intend to
# support (the bundled glibc floor comes from the build machine).
set -euo pipefail

cd "$(dirname "$0")/../.."

PYTHON=${PYTHON:-.venv/bin/python}
BUILD_DIR=build/appimage
APPDIR="$BUILD_DIR/AppDir"
OUTPUT_NAME="KH2.Randomizer-x86_64.AppImage"
APPIMAGETOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
MAX_GLIBC_VERSION=${MAX_GLIBC_VERSION:-2.36}

if [ ! -f extracted_data.zip ]; then
    echo "error: extracted_data.zip not found in the repo root (required for bundling)" >&2
    exit 1
fi

if [ ! -x keyhole ]; then
    echo "error: keyhole not found in the repo root (required for bundling)" >&2
    exit 1
fi

# Without --clean, libraries installed since the last build are not picked up
"$PYTHON" -m PyInstaller --clean --noconfirm "KH2 Randomizer Linux.spec"

# PyInstaller only warns when these are missing, and then the app crashes on X11 (and so in gamescope) on systems with a
# newer libxkbcommon. libxcb.so.1 isn't checked as PyInstaller always leaves that one to the system.
QT_XCB=$(find dist/kh2randomizer/_internal/PySide6 -name libQt6XcbQpa.so.6)
for lib in $(readelf -d "$QT_XCB" | grep -oE 'lib(xcb-|xkbcommon)[^]]+'); do
    if [ ! -e "dist/kh2randomizer/_internal/$lib" ]; then
        echo "error: $lib was not bundled, install it and build again" >&2
        exit 1
    fi
done

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -r dist/kh2randomizer "$APPDIR/usr/bin/kh2randomizer"
install -m 755 packaging/linux/AppRun "$APPDIR/AppRun"
cp packaging/linux/kh2randomizer.desktop "$APPDIR/"
"$PYTHON" -c "from PIL import Image; Image.open('rando.ico').save('$APPDIR/kh2randomizer.png')"
cp "$APPDIR/kh2randomizer.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/kh2randomizer.png"

# Fail before packaging if a local or CI build accidentally raises the Linux
# runtime requirement above the compatibility target.
packaging/linux/check_glibc_compatibility.sh "$APPDIR" "$MAX_GLIBC_VERSION"

APPIMAGETOOL=${APPIMAGETOOL:-appimagetool}
if ! command -v "$APPIMAGETOOL" >/dev/null 2>&1; then
    APPIMAGETOOL="$BUILD_DIR/appimagetool-x86_64.AppImage"
    if [ ! -x "$APPIMAGETOOL" ]; then
        echo "Downloading appimagetool..."
        curl -fL -o "$APPIMAGETOOL" \
            "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
        chmod +x "$APPIMAGETOOL"
    fi
    echo "$APPIMAGETOOL_SHA256  $APPIMAGETOOL" | sha256sum --check -
fi

ARCH=x86_64 "$APPIMAGETOOL" "$APPDIR" "$OUTPUT_NAME"
echo "Built $OUTPUT_NAME"
