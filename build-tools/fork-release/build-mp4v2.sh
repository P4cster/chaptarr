#!/bin/sh
# mp4v2 2.1.1, unmodified pinned sources; source archive supplied by collector.
# Usage: build-mp4v2.sh ARCHIVE WORKDIR DESTDIR
set -eu
archive=$(realpath "$1")
work=$(realpath "$2")
dest=$(realpath "$3")
printf '%s  %s\n' 7a67993a82fbb9b472012f5df2309c7816e7d5ad62a636adcaa83a94317f83a8 "$archive" | sha256sum -c -
mkdir -p "$work/source" "$dest"
tar -xzf "$archive" --strip-components=1 -C "$work/source"
# In-source configure is required by upstream's install rule for generated project.h.
export SOURCE_DATE_EPOCH=1640995200
cmake -S "$work/source" -B "$work/source" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/opt/mp4v2 -DCMAKE_INSTALL_LIBDIR=lib \
    '-DCMAKE_INSTALL_RPATH=$ORIGIN/../lib'
cmake --build "$work/source" --parallel 2
DESTDIR="$dest" cmake --install "$work/source"
"$dest/opt/mp4v2/bin/mp4info" --version
"$dest/opt/mp4v2/bin/mp4tags" --version
"$dest/opt/mp4v2/bin/mp4chaps" --version
