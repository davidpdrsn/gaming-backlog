#!/usr/bin/env bash
# Renders icons/icon.svg into the PNG icons in site/. Needs resvg and magick.
# The sprite is a 32x32 grid, so each size uses a whole number of pixels per
# cell. The 180px Apple icon is 5px per cell (160px), padded with the background.
set -euo pipefail
cd "$(dirname "$0")/.."
resvg -w 32 -h 32 icons/icon.svg site/favicon.png
resvg -w 192 -h 192 icons/icon.svg site/icon-192.png
resvg -w 512 -h 512 icons/icon.svg site/icon-512.png
tmp=$(mktemp -t icon.XXXXXX).png
resvg -w 160 -h 160 icons/icon.svg "$tmp"
magick "$tmp" -background '#14110f' -gravity center -extent 180x180 site/apple-touch-icon.png
rm "$tmp"
