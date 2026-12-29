#!/bin/bash

# Custom third-party packages. Docker CE is upstream DX and stays in Stage 03.
# Each transaction opts into its own disabled repository. Sourced by build.sh.
# rpmfusion_repo_args is filled by stages/01-repositories.sh.

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "ERROR: source stages/04-third-party-packages.sh from build.sh." >&2
    exit 1
fi

# Terra
 dnf_install_with_retry terra \
    sbctl \
    topgrade

# Gaze: resolve once per image build. Use the same version for the dependency
# query and the final install even if the upstream repository changes.
(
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
)

# Install only the independent manager. Native effects are prepared by opted-in
# users after boot, never in this image build. No services are enabled here.
# shellcheck disable=SC2154
kando_archive="kando-kwin-manager-${KANDO_MANAGER_VERSION#v}.tar.gz"
kando_tmp="$(mktemp -d)"
# shellcheck disable=SC2154
download_verified \
    "https://github.com/zany130/kando-kwin-manager/releases/download/${KANDO_MANAGER_VERSION}/${kando_archive}" \
    "${kando_tmp}/${kando_archive}" \
    "${KANDO_MANAGER_SHA256}"
tar --extract --gzip --file="${kando_tmp}/${kando_archive}" \
    --directory="${kando_tmp}" --no-same-owner --no-same-permissions \
    kando-kwin-manager LICENSE
install -Dm0755 "${kando_tmp}/kando-kwin-manager" /usr/bin/kando-kwin-manager
install -Dm0644 "${kando_tmp}/LICENSE" /usr/share/licenses/kando-kwin-manager/LICENSE
rm -rf -- "${kando_tmp}"
