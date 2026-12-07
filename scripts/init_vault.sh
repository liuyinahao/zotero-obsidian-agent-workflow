#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE_DIR="$ROOT_DIR/vault-template"

usage() {
  cat <<'EOF'
Usage:
  ./scripts/init_vault.sh [OPTIONS] <target-vault-path>

Initialize or safely upgrade an Obsidian Vault with the repository's vault-template/.
Creates missing directories and template files without overwriting any existing files.

Arguments:
  <target-vault-path>   Path to the target Obsidian Vault directory.
                        Quote the path if it contains spaces.

Options:
  -n, --dry-run         Preview directories and files that would be created or skipped.
  -h, --help            Show this help message and exit.

Notes:
  - Existing files in the target Vault are NEVER overwritten.
  - Template placeholder files (.gitkeep, .DS_Store) and
    vault-template/obsidian-plugins.example.json are excluded from copying.
EOF
}

DRY_RUN=0
TARGET_ARG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    -n|--dry-run)
      DRY_RUN=1
      shift
      ;;
    --)
      shift
      while [[ $# -gt 0 ]]; do
        if [[ -n "$TARGET_ARG" ]]; then
          echo "Error: Unexpected extra argument '$1'." >&2
          echo "Tip: Wrap paths containing spaces in quotes, e.g. \"/path/to/Obsidian Vault\"." >&2
          exit 2
        fi
        TARGET_ARG="$1"
        shift
      done
      ;;
    -*)
      echo "Error: Unknown option '$1'." >&2
      usage >&2
      exit 2
      ;;
    *)
      if [[ -n "$TARGET_ARG" ]]; then
        echo "Error: Unexpected extra argument '$1'." >&2
        echo "Tip: Wrap paths containing spaces in quotes, e.g. \"/path/to/Obsidian Vault\"." >&2
        exit 2
      fi
      TARGET_ARG="$1"
      shift
      ;;
  esac
done

if [[ -z "$TARGET_ARG" ]]; then
  echo "Error: Missing <target-vault-path>." >&2
  usage >&2
  exit 2
fi

if [[ "$TARGET_ARG" == "~" ]]; then
  TARGET_ARG="$HOME"
elif [[ "$TARGET_ARG" == "~/"* ]]; then
  TARGET_ARG="$HOME/${TARGET_ARG#\~/}"
fi

if [[ ! -d "$TEMPLATE_DIR" ]]; then
  echo "Error: Template directory not found: $TEMPLATE_DIR" >&2
  exit 1
fi

if [[ -e "$TARGET_ARG" && ! -d "$TARGET_ARG" ]]; then
  echo "Error: Target path exists and is not a directory: $TARGET_ARG" >&2
  exit 1
fi

if [[ "$DRY_RUN" -eq 0 ]]; then
  mkdir -p "$TARGET_ARG"
  TARGET_VAULT="$(cd "$TARGET_ARG" && pwd)"
else
  if [[ -d "$TARGET_ARG" ]]; then
    TARGET_VAULT="$(cd "$TARGET_ARG" && pwd)"
  else
    PARENT_DIR="$(dirname "$TARGET_ARG")"
    BASE_NAME="$(basename "$TARGET_ARG")"
    if [[ -d "$PARENT_DIR" ]]; then
      TARGET_VAULT="$(cd "$PARENT_DIR" && pwd)/$BASE_NAME"
    else
      TARGET_VAULT="$TARGET_ARG"
    fi
  fi
fi

TEMPLATE_REAL="$(cd "$TEMPLATE_DIR" && pwd)"
if [[ "$TARGET_VAULT" == "$TEMPLATE_REAL" || "$TARGET_VAULT" == "$TEMPLATE_REAL/"* ]]; then
  echo "Error: Target Vault path cannot be inside vault-template/: $TARGET_VAULT" >&2
  exit 1
fi

dirs_created=0
files_created=0
files_skipped=0

while IFS= read -r -d '' src_dir; do
  rel_dir="${src_dir#"$TEMPLATE_REAL"}"
  rel_dir="${rel_dir#/}"
  [[ -z "$rel_dir" ]] && continue
  dst_dir="$TARGET_VAULT/$rel_dir"
  if [[ ! -d "$dst_dir" ]]; then
    if [[ -e "$dst_dir" ]]; then
      echo "Error: Cannot create directory '$dst_dir' because a file exists at that path." >&2
      exit 1
    fi
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[dry-run][mkdir]  $rel_dir/"
    else
      mkdir -p "$dst_dir"
      echo "[mkdir]  $rel_dir/"
    fi
    dirs_created=$((dirs_created + 1))
  fi
done < <(find "$TEMPLATE_REAL" -mindepth 1 \( -name .git -prune -o -type d -print0 \) | LC_ALL=C sort -z)

while IFS= read -r -d '' src_file; do
  rel_file="${src_file#"$TEMPLATE_REAL/"}"
  base_name="$(basename "$src_file")"
  case "$base_name" in
    .gitkeep|.DS_Store|obsidian-plugins.example.json)
      continue
      ;;
  esac
  dst_file="$TARGET_VAULT/$rel_file"
  if [[ -e "$dst_file" || -L "$dst_file" ]]; then
    echo "[skip]   $rel_file (already exists)"
    files_skipped=$((files_skipped + 1))
  else
    if [[ "$DRY_RUN" -eq 1 ]]; then
      echo "[dry-run][create] $rel_file"
    else
      mkdir -p "$(dirname "$dst_file")"
      cp -p "$src_file" "$dst_file"
      echo "[create] $rel_file"
    fi
    files_created=$((files_created + 1))
  fi
done < <(find "$TEMPLATE_REAL" -mindepth 1 \( -name .git -prune -o -type f -print0 \) | LC_ALL=C sort -z)

echo ""
if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "Dry-run complete for target Vault: $TARGET_VAULT"
else
  echo "Initialized Obsidian Vault at: $TARGET_VAULT"
fi
echo "Summary: $dirs_created directories created, $files_created files created, $files_skipped existing files preserved."
if [[ -f "$TEMPLATE_REAL/obsidian-plugins.example.json" ]]; then
  echo "Note: obsidian-plugins.example.json was NOT copied into the Vault root; review $TEMPLATE_DIR/obsidian-plugins.example.json manually if you want recommended Obsidian plugin settings."
fi
