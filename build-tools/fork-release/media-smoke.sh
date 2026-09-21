#!/bin/sh
# Disposable synthesized media only; no library mounts or network.
set -eu
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
ffmpeg -hide_banner -loglevel error -f lavfi -i anullsrc=r=44100:cl=mono -t 2 -c:a aac "$work/probe.m4b"
mp4tags --song 'Source delivery probe' --artist 'Synthetic' "$work/probe.m4b"
mp4info "$work/probe.m4b" > "$work/info"
printf '00:00:00.000 First\n00:00:01.000 Second\n' > "$work/probe.chapters.txt"
mp4chaps -i "$work/probe.m4b"
mp4chaps -l "$work/probe.m4b" > "$work/chapters"
ffprobe -v error -show_entries format_tags=title,artist -show_chapters -of json "$work/probe.m4b"
# POSIX shell checks: fail if the actual tools failed to preserve the tags/chapters.
case "$(while IFS= read -r line; do printf '%s\n' "$line"; done < "$work/info")" in
  *'Source delivery probe'*'Synthetic'*) ;; *) exit 1;;
esac
case "$(while IFS= read -r line; do printf '%s\n' "$line"; done < "$work/chapters")" in
  *First*Second*) ;; *) exit 1;;
esac
printf 'media-tools: PASS (AAC encode/read, MP4 tags and chapter import/read)\n'
