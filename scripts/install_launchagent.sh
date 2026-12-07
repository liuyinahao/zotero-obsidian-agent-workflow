#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
LABEL="com.local.zotero-obsidian-agent"
PREVIEW_PLIST="$DIST_DIR/${LABEL}.plist"
TARGET_PLIST="$HOME/Library/LaunchAgents/${LABEL}.plist"
LOG_DIR="$HOME/Library/Logs/zotero-obsidian-agent"

mkdir -p "$DIST_DIR"

cat > "$PREVIEW_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${ROOT_DIR}/scripts/run_backend.sh</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${ROOT_DIR}</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${LOG_DIR}/stdout.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/stderr.log</string>
</dict>
</plist>
EOF

echo "Generated LaunchAgent plist at: $PREVIEW_PLIST"

if [[ "${1:-}" == "--install" ]]; then
  mkdir -p "$HOME/Library/LaunchAgents" "$LOG_DIR"
  cp "$PREVIEW_PLIST" "$TARGET_PLIST"
  launchctl unload "$TARGET_PLIST" >/dev/null 2>&1 || true
  launchctl load "$TARGET_PLIST"
  echo "Installed and loaded LaunchAgent: $TARGET_PLIST"
else
  echo "Dry-run only. Pass --install to copy to $TARGET_PLIST and load via launchctl."
fi
