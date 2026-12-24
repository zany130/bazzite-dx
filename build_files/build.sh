#!/bin/bash
# shellcheck source-path=SCRIPTDIR
# Pins are read by the sourced stages. `shellcheck -x` follows those files.
# shellcheck disable=SC2034,SC1091

# Image build entry point. The Containerfile runs this once.
# Most stages are sourced so shell state, including rpmfusion_repo_args and
# fortyfive_repo_id, is shared. Stage 03 has no shared shell state and runs as
# its own process, matching the upstream Bazzite DX package script.
#
# Stage 03 is the upstream DX package layer, including Docker CE. Omit that
# command to drop the layer later, and adjust the Stage 08 units that
# depend on it. See stages/03-dx-packages.sh and stages/08-services.sh.
#
# Version pins stay in this file. Renovate's regex managers and
# refind-checksums.yml match build_files/build.sh only.

set -ouex pipefail

# renovate: datasource=github-release-attachments depName=jlobue10/rEFInd_GUI
REFIND_GUI_VERSION="v3.5.8"
REFIND_GUI_SHA256="1d1d87d0206ad5e408dbd45b000613ae9e6e48723edb6c92d8c70ba22c4fa6da"
# Updated on Renovate PRs by refind-checksums.yml before dispatching the image build.
REFIND_GUI_SOURCE_SHA256="94fb78edbc2bac425a794abb8dcbabc2d9b6ced39f65b3531f33a8b842af543c"

# renovate: datasource=github-release-attachments depName=zany130/kando-kwin-manager
KANDO_MANAGER_VERSION="v0.2.0"
KANDO_MANAGER_SHA256="249080f87d5c71433cba3ee2e0565300bad0f8012a25a534e49406c8c5d9d05f"

# renovate: datasource=github-releases depName=zany130/cockpit-probe versioning=loose
COCKPIT_HARDWARE_PROBE_VERSION="v1.0"
# SHA256 is NOT auto-updated by Renovate; update manually when COCKPIT_HARDWARE_PROBE_VERSION changes.
COCKPIT_HARDWARE_PROBE_SHA256="bd8ead0406fd6bdab8b998b1c148e56beb6c053a2c84ee126043cbc8435f78bc"

# renovate: datasource=github-releases depName=zany130/cockpit-diagnostics versioning=loose
COCKPIT_DIAGNOSTICS_VERSION="V1.0"
# SHA256 is NOT auto-updated by Renovate; update manually when COCKPIT_DIAGNOSTICS_VERSION changes.
COCKPIT_DIAGNOSTICS_SHA256="809ad753057820d23406c57d7c5c67fd711e1262a7f5188a26240cf573bffcf1"

# renovate: datasource=github-releases depName=NGxID18/Cockpit-BtrfsManager versioning=loose
COCKPIT_BTRFS_MANAGER_VERSION="v1.0.1"
# SHA256 is NOT auto-updated by Renovate; update manually when COCKPIT_BTRFS_MANAGER_VERSION changes.
COCKPIT_BTRFS_MANAGER_SHA256="d0794a6f2a7be39327fd452fbe5b125b399598032d5e6b96bdc2eaf063cf5031"

# renovate: datasource=github-release-attachments depName=leuyim/cockpit-media-browser
COCKPIT_MEDIA_BROWSER_VERSION="v2.3.0"
COCKPIT_MEDIA_BROWSER_SHA256="12bf49bb001818638ff023c072c4231eeafc235b6a60d193689dfcdead3123c8"

# renovate: datasource=github-releases depName=realmcuser/cockpit-nspawn versioning=loose
COCKPIT_NSPAWN_VERSION="v1.0.0-86"
# SHA256 is NOT auto-updated by Renovate; update manually when COCKPIT_NSPAWN_VERSION changes.
COCKPIT_NSPAWN_SHA256="1c230b1bec348a94fdb3b3910c932cacbd6a8efe7d44f39e4615cc27522bd149"

BUILD_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# shellcheck source=lib/common.sh
source "${BUILD_ROOT}/lib/common.sh"
# shellcheck source=lib/repositories.sh
source "${BUILD_ROOT}/lib/repositories.sh"
# shellcheck source=lib/copr.sh
source "${BUILD_ROOT}/lib/copr.sh"

# shellcheck source=stages/01-repositories.sh
source "${BUILD_ROOT}/stages/01-repositories.sh"
# shellcheck source=stages/02-fedora-packages.sh
source "${BUILD_ROOT}/stages/02-fedora-packages.sh"
bash "${BUILD_ROOT}/stages/03-dx-packages.sh"
# shellcheck source=stages/04-third-party-packages.sh
source "${BUILD_ROOT}/stages/04-third-party-packages.sh"
# shellcheck source=stages/05-copr-packages.sh
source "${BUILD_ROOT}/stages/05-copr-packages.sh"
# shellcheck source=stages/06-cockpit.sh
source "${BUILD_ROOT}/stages/06-cockpit.sh"
# shellcheck source=stages/07-refind-gui.sh
source "${BUILD_ROOT}/stages/07-refind-gui.sh"
# shellcheck source=stages/08-services.sh
source "${BUILD_ROOT}/stages/08-services.sh"
