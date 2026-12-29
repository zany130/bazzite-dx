#!/bin/bash
# Install the base RPM only. No desktop extensions, shared authselect profile
# or greeter policy. Enrollment and polkit activation happen after boot.
set -euo pipefail
# Common helpers are mounted under /ctx at build time.
# shellcheck disable=SC1091
source "$(dirname "$0")/lib/common.sh"
[[ "$(rpm -E '%{fedora}.%{_arch}')" == 45.x86_64 ]] || {
    echo "Review the pinned Gaze release for this Fedora version/architecture." >&2
    exit 1
}
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
package=gaze-0.7.0-1.fc45.x86_64.rpm
download_verified "https://github.com/GunduLabs/gaze/releases/download/v0.7.0/$package" \
    "$work/$package" 66dba4a3cb03e11cd6f591ab66387f81f518ceb9caeca7ac2be9d2cfbffaec7c
curl --fail --location --retry 3 --proto '=https' \
    https://packages.gundulabs.com/keys/gundulabs-repo.asc -o "$work/key.asc"
# Verify against the publisher in a disposable keyring, never authorize it
# globally. Require a signature as well as the pinned release digest.
mkdir -m 0700 "$work/keys"
keys=(rpmkeys --dbpath "$work/keys" --define '_keyring rpmdb')
"${keys[@]}" --import "$work/key.asc"
"${keys[@]}" --define '_pkgverify_level signature' --checksig "$work/$package"

pam_snapshot() {
    find /etc/pam.d /usr/lib/pam.d -type f -print0 | sort -z | xargs -0 -r sha256sum
}
before="$(pam_snapshot)"
# Resolve dependencies normally before suppressing Gaze's greeter-policy
# postinstall script. No other RPM should need noscripts.
rpm -qp --requires "$work/$package" | grep -v '^rpmlib(' > "$work/deps"
mapfile -t deps < "$work/deps"
dnf5 install -y --setopt=install_weak_deps=False "${deps[@]}"
dnf5 install -y --setopt=install_weak_deps=False --setopt=tsflags=noscripts "$work/$package"
[[ "$(pam_snapshot)" == "$before" ]] || { echo 'PAM changed installing Gaze' >&2; exit 1; }
rpm -q gaze
test -x /usr/bin/gaze
test -x /usr/bin/gazed
test -f /usr/lib64/security/pam_gaze.so
test -f /usr/lib/systemd/system/gazed.service
test -f /usr/lib64/security/pam_exec.so
test -f /usr/lib64/security/pam_succeed_if.so
test -f /etc/gaze/config.toml
# Select both Lenovo streams by USB ID, independent of OBS and hotplug order.
sed -i -e 's/^level = "medium"$/level = "maximum"/' \
    -e 's/^rgb = "primary"$/rgb = "usb:17ef:4839"\nir = "usb:17ef:4839"/' \
    -e 's/^ir_model = false$/ir_model = true/' /etc/gaze/config.toml
chmod 0755 /usr/libexec/bazzite-dx-gaze
/usr/libexec/bazzite-dx-gaze check-config
