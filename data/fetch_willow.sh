#!/bin/sh
# Download Google Quantum AI's Willow surface-code dataset (CC-BY-4.0, https://doi.org/10.5281/zenodo.13273331)
# and check its MD5 against the value Zenodo lists. About 5.7 GB.
# usage: data/fetch_willow.sh DIR
set -eu
DIR=${1:?usage: fetch_willow.sh DIR}
URL=https://zenodo.org/records/13273331/files/google_105Q_surface_code_d3_d5_d7.zip
MD5=21fa6ad35b395d838ebcdbc92e364a12
SIZE=5716907033
mkdir -p "$DIR"; F="$DIR/google_105Q_surface_code_d3_d5_d7.zip"
curl -L --fail -C - -o "$F" "$URL"
if command -v md5sum >/dev/null 2>&1; then GOT=$(md5sum "$F" | cut -d' ' -f1); else GOT=$(md5 -q "$F"); fi
echo "size $(wc -c < "$F" | tr -d ' ') (expected $SIZE), md5 $GOT (expected $MD5)"
[ "$GOT" = "$MD5" ] || { echo "MD5 MISMATCH"; exit 1; }
echo OK
