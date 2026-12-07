#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLUGIN_DIR="$ROOT_DIR/plugin"
DIST_DIR="$ROOT_DIR/dist"
OUT_XPI="$DIST_DIR/zotero-obsidian-agent.xpi"

VENDOR="$PLUGIN_DIR/content/vendor"
for asset in markdown-it/markdown-it.min.js katex/katex.min.js katex/katex.min.css \
  katex/fonts/KaTeX_Main-Regular.woff2 mermaid/mermaid.min.js mermaid/render.html mermaid/render.js; do
  if [[ ! -s "$VENDOR/$asset" ]]; then
    echo "Missing offline asset: $asset" >&2
    exit 1
  fi
done

mkdir -p "$DIST_DIR"
STAGING_DIR="$(mktemp -d "$DIST_DIR/.xpi-build.XXXXXX")"
trap 'rm -rf "$STAGING_DIR"' EXIT
(
  cd "$PLUGIN_DIR"
  zip -qr "$STAGING_DIR/plugin.xpi" . -x '*.DS_Store' -x '__MACOSX*'
)
unzip -tq "$STAGING_DIR/plugin.xpi"
mv -f "$STAGING_DIR/plugin.xpi" "$OUT_XPI"
printf 'Built XPI (%s bytes): %s\n' "$(wc -c < "$OUT_XPI" | tr -d ' ')" "$OUT_XPI"
