#!/bin/bash

# Custom COPR packages. Registration stays inside copr_install_isolated so a
# new COPR is disabled before its install. Sourced by build.sh.
# This stage does not depend on Stage 03.

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    echo "ERROR: source stages/05-copr-packages.sh from build.sh." >&2
    exit 1
fi

copr_install_isolated matinlotfali/KDE-Rounded-Corners \
    kwin-effect-roundcorners

copr_install_isolated loteran/arctis-sound-manager \
    arctis-sound-manager

# The Arctis RPM writes a second, enabled COPR in its postinstall script.
# Deck already provides /usr/lib64/ladspa/librnnoise_ladspa.so.
if [[ -f /etc/yum.repos.d/_asm-noise-suppression-for-voice.repo ]]; then
    dnf5 config-manager setopt 'copr:copr.fedoraproject.org:lkiesow:noise-suppression-for-voice.enabled=0'
fi

copr_install_isolated rok/cdemu \
    --setopt=install_weak_deps=False \
    --setopt=tsflags=noscripts \
    cdemu-client \
    cdemu-daemon \
    gcdemu

# Howdy is installed but must never activate PAM during the image build.
# Require RPM signature checking even if an inherited DNF setting differs.
dnf5 install -y acl
howdy_repo_id="$(copr_repo_id alvarogarinf/howdy)"
howdy_pam_before="$(find /etc/pam.d /usr/lib/pam.d -type f -print0 | sort -z | xargs -0 -r sha256sum)"
copr_install_isolated alvarogarinf/howdy \
    --setopt=pkg_gpgcheck=1 \
    --setopt="${howdy_repo_id}.pkg_gpgcheck=1" \
    howdy howdy-data howdy-selinux python3-dlib
# Verify that the transaction installed native packages, not a mismatched
# Fedora/Python ABI, and that the PAM module and SELinux policy are present.
howdy_fedora="$(rpm -E '%{fedora}')"
for package in howdy howdy-data howdy-selinux python3-dlib; do
    release="$(rpm -q --qf '%{RELEASE}' "${package}")"
    if [[ "${release}" != *".fc${howdy_fedora}" ]]; then
        echo "ERROR: ${package} is not built for Fedora ${howdy_fedora}: ${release}" >&2
        exit 1
    fi
done
test -f /usr/lib64/security/pam_howdy.so
test -f /usr/share/selinux/packages/targeted/howdy.pp.bz2
/usr/bin/python3 -c 'import dlib, cv2, numpy; print("Howdy dependencies:", dlib.__version__, cv2.__version__)'
howdy_pam_after="$(find /etc/pam.d /usr/lib/pam.d -type f -print0 | sort -z | xargs -0 -r sha256sum)"
if [[ "${howdy_pam_before}" != "${howdy_pam_after}" ]]; then
    echo "ERROR: Howdy installation changed PAM configuration unexpectedly." >&2
    exit 1
fi
