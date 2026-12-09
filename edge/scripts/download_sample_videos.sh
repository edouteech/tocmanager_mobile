#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${SCRIPT_DIR}/../sample_videos"
BASE_URL="https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master"

mkdir -p "${TARGET_DIR}"

has_mp4_signature() {
  local file_path="$1"
  python3 -c '
import sys
with open(sys.argv[1], "rb") as f:
    head = f.read(64)
sys.exit(0 if b"ftyp" in head else 1)
' "$file_path"
}

download_clip() {
  local filename="$1"
  local dest="${TARGET_DIR}/${filename}"
  local tmp="${dest}.tmp"

  if [[ -f "${dest}" ]] && has_mp4_signature "${dest}"; then
    echo "OK (deja present): ${filename}"
    return 0
  fi

  echo "Telechargement de ${filename}..."
  curl -fL --retry 3 --retry-delay 2 -o "${tmp}" "${BASE_URL}/${filename}"
  if ! has_mp4_signature "${tmp}"; then
    rm -f "${tmp}"
    echo "Erreur: fichier invalide (en-tete MP4 absent) pour ${filename}" >&2
    return 1
  fi
  mv "${tmp}" "${dest}"
  echo "OK: ${filename} pret dans ${TARGET_DIR}"
}

if [[ "${1:-}" == "--quick" ]]; then
  download_clip "bottle-detection.mp4"
  exit 0
fi

download_clip "people-detection.mp4"
download_clip "store-aisle-detection.mp4"
download_clip "bottle-detection.mp4"
