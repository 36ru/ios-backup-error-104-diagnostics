#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="$ROOT_DIR/build"
SOURCE_VERSION="1.3.0-8.1build3"
SOURCE_DIR="$BUILD_DIR/libimobiledevice-1.3.0"
PATCH_FILE="$ROOT_DIR/patches/idevicebackup2-1.3.0-diagnostics.patch"

echo "=== iOS Backup Error 104 Diagnostics ==="

# Check required tools
for cmd in apt dpkg-source autoreconf make patch gcc strings; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Error: required command '$cmd' not found." >&2
        exit 1
    fi
done

# Check diagnostic patch
if [[ ! -f "$PATCH_FILE" ]]; then
    echo "Error: diagnostic patch not found." >&2
    exit 1
fi

mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

# Download and extract source package
if [[ ! -d "$SOURCE_DIR" ]]; then
    echo "Downloading libimobiledevice $SOURCE_VERSION..."
    apt source "libimobiledevice=$SOURCE_VERSION"
fi

cd "$SOURCE_DIR"

# Apply diagnostic patch
if patch --dry-run --forward -p1 < "$PATCH_FILE" >/dev/null 2>&1; then
    echo "Applying diagnostic patch..."
    patch --forward -p1 < "$PATCH_FILE"
elif patch --dry-run --reverse -p1 < "$PATCH_FILE" >/dev/null 2>&1; then
    echo "Diagnostic patch already applied."
else
    echo "Error: patch is incompatible with the source code." >&2
    exit 1
fi

# Build
echo "Preparing build..."
autoreconf -fi

echo "Configuring..."
./configure --disable-python

echo "Compiling..."
make -j"$(nproc)"

# Verify diagnostic binary
BINARY="$SOURCE_DIR/tools/.libs/idevicebackup2"

for marker in FILE_BEGIN FILE_END REMOTE_MESSAGE; do
    if ! strings "$BINARY" | grep -F "$marker" >/dev/null; then
        echo "Error: diagnostic marker '$marker' not found." >&2
        exit 1
    fi
done

echo
echo "=== Build successful ==="
"$SOURCE_DIR/tools/idevicebackup2" --version
echo
echo "Diagnostic executable:"
echo "$SOURCE_DIR/tools/idevicebackup2"
echo
echo "System libimobiledevice has not been replaced."
