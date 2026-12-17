#!/bin/bash

# Download helpers for build.sh.
# Sourced into the image build; executing this file does not install anything.

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "ERROR: source lib/common.sh from build.sh." >&2
    exit 1
fi

# Check a downloaded file against a pinned SHA-256.
# Two spaces match the format `sha256sum -c` expects.
verify_sha256() {
    local dest="${1}"
    local sha256="${2}"

    echo "${sha256}  ${dest}" | sha256sum -c -
}

# Download with the same retry flags previously inlined at each call site.
download_verified() {
    local url="${1}"
    local dest="${2}"
    local sha256="${3}"

    curl --fail-with-body --retry 3 -Lo "${dest}" "${url}"
    verify_sha256 "${dest}" "${sha256}"
}

# Download a pinned RPM, verify it, install it, and remove the temporary file.
# install_pinned_rpm SHA256 RPM_FILENAME URL
install_pinned_rpm() {
    local sha256="${1}"
    local rpm_name="${2}"
    local url="${3}"

    echo "Downloading ${rpm_name}..."
    download_verified "${url}" "/tmp/${rpm_name}" "${sha256}"
    echo "Installing ${rpm_name}..."
    dnf5 install -y "/tmp/${rpm_name}"
    rm -f "/tmp/${rpm_name}"
}

# Chunkah's RPM parser cannot read RPM v6 database entries with no SIZE tag.
# Preserve their files as attributed components, then remove only those entries.
prepare_rpm_database_for_chunkah() {
    local packages package package_files package_file files_marked

    packages="$(rpm -qa --qf '%{NEVRA}\t%{RPMFORMAT}\t%{SIZE}\n' |
        awk -F '\t' '$2 == "6" && $3 == "(none)" { print $1 }')"
    [[ -n "${packages}" ]] || return 0

    if ! command -v setfattr >/dev/null 2>&1; then
        dnf5 install -y attr
        packages="$(rpm -qa --qf '%{NEVRA}\t%{RPMFORMAT}\t%{SIZE}\n' |
            awk -F '\t' '$2 == "6" && $3 == "(none)" { print $1 }')"
    fi
    [[ -n "${packages}" ]] || return 0
    if ! command -v setfattr >/dev/null 2>&1; then
        echo "ERROR: setfattr is required to prepare RPM v6 packages for Chunkah." >&2
        return 1
    fi

    while IFS= read -r package; do
        echo "Preparing RPM v6 package ${package} for Chunkah."
        package_files="$(rpm -ql "${package}")"
        [[ -n "${package_files}" ]] || {
            echo "ERROR: RPM file list is empty for ${package}." >&2
            return 1
        }

        files_marked=0
        while IFS= read -r package_file; do
            if [[ -f "${package_file}" && ! -L "${package_file}" ]]; then
                setfattr -n user.component -v "rpm/${package}" "${package_file}"
                ((files_marked += 1))
            fi
        done <<< "${package_files}"
        if (( files_marked == 0 )); then
            echo "ERROR: No regular files found for RPM v6 package ${package}." >&2
            return 1
        fi

        rpm -e --justdb --nodeps "${package}"
    done <<< "${packages}"
}

# GitHub tags v1.0 and V1.0 are published as 1.0.0 RPM versions.
loose_rpm_version() {
    local version="${1#[Vv]}"

    if [[ "${version}" =~ ^[0-9]+\.[0-9]+$ ]]; then
        version="${version}.0"
    fi
    printf '%s\n' "${version}"
}
