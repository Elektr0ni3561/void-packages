#!/usr/bin/env bash
set -euo pipefail

name=$1
filename=$2
helper=$(command -v xbps-uchroot)
if [[ ! -x "$helper" || ! -u "$helper" ]]; then
    echo "Expected executable setuid xbps-uchroot for builder" >&2
    exit 1
fi

export XBPS_CHROOT_CMD=uchroot
printf 'XBPS_CHROOT_CMD=uchroot\n' > etc/conf.ci
./xbps-src -c ci -r actions binary-bootstrap
./xbps-src -c ci -r actions pkg "$name"

mkdir out
for file in "hostdir/binpkgs/actions/$filename" "hostdir/binpkgs/actions/nonfree/$filename"; do
    if [[ -s "$file" ]]; then
        cp -- "$file" out/
        exit 0
    fi
done
echo "Missing build output: $filename" >&2
exit 1
