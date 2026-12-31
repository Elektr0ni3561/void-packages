#!/usr/bin/env bash
set -euo pipefail
packages=()
while IFS= read -r line || [[ -n "$line" ]]; do
    read -r name extra <<< "${line%%#*}"
    [[ -n "$name" ]] || continue
    if [[ -n "$extra" || ! "$name" =~ ^[a-zA-Z0-9_+][a-zA-Z0-9_+.-]*$ || ! -f "srcpkgs/$name/template" ]]; then
        echo "Invalid entry or missing template: $line" >&2
        exit 1
    fi
    packages+=("$name")
done < .github/xbps/packages.txt
(( ${#packages[@]} )) || { echo "Fill .github/xbps/packages.txt first" >&2; exit 1; }

id
helper=$(command -v xbps-uchroot)
ls -l "$helper"
if [[ ! -x "$helper" || ! -u "$helper" ]]; then
    echo "Expected executable setuid xbps-uchroot for builder" >&2
    exit 1
fi
export XBPS_CHROOT_CMD=uchroot
printf '\nXBPS_CHROOT_CMD=uchroot\n' >> etc/conf
echo "Using XBPS_CHROOT_CMD=$XBPS_CHROOT_CMD"
./xbps-src binary-bootstrap
for name in "${packages[@]}"; do
    ./xbps-src pkg "$name"
done

mkdir out
while IFS= read -r -d '' file; do
    dest="out/${file##*/}"
    [[ ! -e "$dest" ]] || { echo "Duplicate: $dest" >&2; exit 1; }
    cp -- "$file" "$dest"
done < <(find hostdir/binpkgs -type f -name '*.x86_64.xbps' ! -path '*/debug/*' -print0)
compgen -G 'out/*.xbps' >/dev/null || { echo 'No x86_64 packages produced' >&2; exit 1; }
