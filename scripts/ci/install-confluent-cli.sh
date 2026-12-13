#!/usr/bin/env bash
# Install a pinned Confluent CLI.
# https://cnfl.io/cli looks up an empty "latest" tag and exits 1 (Dec 2026).
set -euo pipefail

VER="${CONFLUENT_CLI_VERSION:-4.84.0}"
BIND="${1:-/usr/local/bin}"
BASE="https://packages.confluent.io/confluent-cli/archives/${VER}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

curl -fsSL --http1.1 -o "${TMP}/confluent.tgz" "${BASE}/confluent_linux_amd64.tar.gz"
curl -fsSL --http1.1 -o "${TMP}/checksums.txt" "${BASE}/confluent_checksums.txt"

expected="$(awk '$2 == "confluent_linux_amd64.tar.gz" { print $1 }' "${TMP}/checksums.txt")"
actual="$(sha256sum "${TMP}/confluent.tgz" | awk '{ print $1 }')"
if [[ -z "${expected}" || "${expected}" != "${actual}" ]]; then
  echo "FAIL: Confluent CLI ${VER} checksum mismatch" >&2
  exit 1
fi

tar -xzf "${TMP}/confluent.tgz" -C "${TMP}" confluent/confluent
install -m 0755 "${TMP}/confluent/confluent" "${BIND}/confluent"
confluent version
