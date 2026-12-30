#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Giovanni Manzoni
#
# Vulnerability scan of an image and of this repository, run by CI: tools/scan.sh IMAGE
#
# Trivy is the release archive at an exact version, checked against the SHA-256 written here (the Linux-64bit line of
# trivy_<version>_checksums.txt; change both together). Not used on purpose: aquasecurity/trivy-action and setup-trivy,
# whose tags were force-pushed to malware in March 2026 (GHSA-69fq-xp46-6x23).
#
# Only findings that have a fixed release fail. For Alpine packages Trivy knows only those Alpine has fixed.
set -eu

VERSION=0.77.0
SHA256=c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6

image=${1:?usage: tools/scan.sh IMAGE}
dir=$(mktemp -d)
trap 'rm -rf "${dir:?}"' EXIT
trap 'exit 130' HUP INT TERM

archive=trivy_${VERSION}_Linux-64bit.tar.gz
curl --proto '=https' --tlsv1.2 --fail --silent --show-error --location --retry 3 \
    --output "$dir/$archive" "https://github.com/aquasecurity/trivy/releases/download/v$VERSION/$archive"
echo "$SHA256  $dir/$archive" | sha256sum -c -
tar -xzf "$dir/$archive" -C "$dir" trivy

trivy() {
    "$dir/trivy" "$@" --cache-dir "$dir/cache" --no-progress --exit-code 1
}

failed=0
# What ships, every severity.
trivy image --scanners vuln,secret --ignore-unfixed "$image" || failed=1
# The lock file, the test and development tools included, every severity.
trivy fs --scanners vuln --include-dev-deps --ignore-unfixed . || failed=1
# Committed secrets and the Dockerfile.
trivy fs --scanners secret,misconfig --severity HIGH,CRITICAL . || failed=1
exit "$failed"
