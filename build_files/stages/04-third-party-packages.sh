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

# Install dependencies with their normal scripts. Gaze's KDE script enables
# lock-screen PAM automatically, so skip scriptlets for the Gaze RPMs.
gaze_packages=(gaze gaze-gui gaze-kde)
gaze_requires="$(dnf5 -y --repo=gundulabs repoquery --available --latest-limit=1 \
    --requires "${gaze_packages[@]}")"
mapfile -t gaze_deps < <(grep -Ev '^(rpmlib\(|$)' <<< "$gaze_requires")
dnf5 install -y --setopt=install_weak_deps=False -- "${gaze_deps[@]}"
dnf_install_with_retry gundulabs --from-repo=gundulabs \
    --setopt=install_weak_deps=False --setopt=tsflags=noscripts "${gaze_packages[@]}"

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
