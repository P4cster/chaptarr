#!/bin/sh
# Build a binary-only probe, then exercise a copy of the actual publish with no
# NuGet probing fallback. Never put test binaries into the application runtime.
set -eu
runtime=$(realpath "$1")
output=$2
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir "$output"
output=$(realpath "$output")
dotnet build "$here/migration-probe/MigrationProbe.csproj" -c Release \
    -p:RuntimePath="$runtime" -p:BaseIntermediateOutputPath="$output/obj/" \
    -o "$output/bin"
cp -a "$runtime" "$output/runtime"
cp "$output/bin/MigrationProbe.dll" "$output/runtime/"
dotnet exec --depsfile "$output/runtime/Chaptarr.deps.json" \
    --runtimeconfig "$output/runtime/Chaptarr.runtimeconfig.json" \
    "$output/runtime/MigrationProbe.dll"
