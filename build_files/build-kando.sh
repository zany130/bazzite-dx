#!/bin/bash
# shellcheck source-path=SCRIPTDIR
# shellcheck disable=SC1091
set -ouex pipefail

# Update the checksum together with the upstream release.
# renovate: datasource=github-releases depName=kando-menu/kwin-integration
KANDO_KWIN_VERSION="v0.4.2"
KANDO_KWIN_SHA256="f2dc86aa6fcdb46576d8d03875cc2497b36a63e2519cab0db62a3a8c523be7b8"

# shellcheck source=lib/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

workdir="$(mktemp -d)"

# Development dependencies must not replace KWin or Qt packages from the image.
rpm -qa --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\n' |
    grep -E '^(kwin(-|[0-9])|qt6-)' | sort > "${workdir}/runtime-rpms"
grep -qE '^kwin(-|[0-9])' "${workdir}/runtime-rpms"

dnf5 install -y gcc-c++ cmake ninja-build extra-cmake-modules \
    kwin-devel kf6-kcoreaddons-devel libdrm-devel libepoxy-devel \
    wayland-devel libxkbcommon-devel libxcb-devel xcb-util-devel \
    mesa-libGL-devel libinput-devel qt6-qtbase-devel

while IFS= read -r package; do
    if ! rpm -q "${package}" >/dev/null; then
        echo "ERROR: Runtime package ${package} changed while installing build dependencies." >&2
        exit 1
    fi
done < "${workdir}/runtime-rpms"

download_verified \
    "https://codeload.github.com/kando-menu/kwin-integration/tar.gz/refs/tags/${KANDO_KWIN_VERSION}" \
    "${workdir}/kando-kwin.tar.gz" "${KANDO_KWIN_SHA256}"
mkdir -p "${workdir}/source"
tar -xzf "${workdir}/kando-kwin.tar.gz" -C "${workdir}/source" --strip-components=1
cmake -S "${workdir}/source" -B "${workdir}/build" -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build "${workdir}/build"
install -m 0755 "${workdir}/build/bin/kwin/effects/plugins/kandointegration.so" /kandointegration.so
