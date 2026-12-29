#!/bin/bash
# Install the base RPM only. No desktop extensions, shared authselect profile
# or greeter policy. Enrollment and polkit activation happen after boot.
set -euo pipefail
# Common helpers are mounted under /ctx at build time.
# shellcheck disable=SC1091
source "$(dirname "$0")/lib/repositories.sh"

# Resolve once per image build. Use the same version for the dependency
# query and the final install even if the upstream repository changes.
query=(dnf5 -y --repo=gundulabs)
package="$("${query[@]}" --refresh repoquery --available --latest-limit=1 \
    --queryformat '%{name}-%{version}-%{release}.%{arch}\n' gaze)"
if [[ ! "$package" =~ ^gaze-[[:alnum:].+_~^-]+$ ]]; then
    echo "Expected exactly one Gaze build from Gundu Labs, got: $package" >&2
    exit 1
fi

pam_snapshot() {
    find /etc/pam.d /usr/lib/pam.d -type f -print0 | sort -z | xargs -0 -r sha256sum
}
before="$(pam_snapshot)"
# Resolve dependencies normally before suppressing Gaze's greeter-policy
# postinstall script. No other RPM should need noscripts.
requires="$("${query[@]}" repoquery --available --requires "$package")"
mapfile -t deps < <(grep -Ev '^(rpmlib\(|$)' <<< "$requires")
(( ${#deps[@]} )) || { echo 'No Gaze dependencies found' >&2; exit 1; }
dnf5 install -y --setopt=install_weak_deps=False -- "${deps[@]}"
dnf_install_with_retry gundulabs --from-repo=gundulabs \
    --setopt=install_weak_deps=False --setopt=tsflags=noscripts "$package"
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
