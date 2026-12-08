#!/bin/bash
# Build the temporary KDE bug 524210 plugin for the Discover package in this
# Fedora image. Run inside a Fedora container, not on a user machine.
set -euo pipefail
cd /tmp
rm -rf /tmp/kns-524210
mkdir -p /tmp/kns-524210/out
dnf install -y --setopt=install_weak_deps=False plasma-discover plasma-discover-kns \
  rpm-build patchelf cmake ninja-build gcc-c++
dnf builddep -y plasma-discover
nevra="$(rpm -q plasma-discover)"
dnf download --source plasma-discover --destdir /tmp/kns-524210/srpm
srpm=(/tmp/kns-524210/srpm/plasma-discover-*.src.rpm)
test "${#srpm[@]}" -eq 1
top=/tmp/kns-524210/rpmbuild
rpm -i --define "_topdir ${top}" "${srpm[0]}"
spec=(${top}/SPECS/*.spec)
test "${#spec[@]}" -eq 1
rpmbuild -bp --nodeps --define "_topdir ${top}" "${spec[0]}"
source="$(find "${top}/BUILD" -path '*/libdiscover/backends/KNSBackend/KNSBackend.cpp' -print)"
test "$(printf '%s\n' "${source}" | wc -l)" -eq 1
needle='KNSCore::SearchRequest(KNSCore::SortMode::Newest, knsFilter, {}, {}, -1, ENGINE_PAGE_SIZE)'
fixed='KNSCore::SearchRequest(KNSCore::SortMode::Newest, knsFilter, {}, {}, 0, ENGINE_PAGE_SIZE)'
count="$(grep -F -c "${needle}" "${source}" || true)"
if test "${count}" != 1; then
  echo "Discover ${nevra} does not contain the page -1 request; no plugin is published."
  mkdir -p /tmp/kns-524210/out
  echo "${nevra}" > /tmp/kns-524210/out/UPSTREAM_FIXED
  if [[ -d /out ]]; then
    cp -a /tmp/kns-524210/out/. /out/
  fi
  exit 0
fi
python3 - "${source}" "${needle}" "${fixed}" << 'PY'
import pathlib, sys
path, needle, fixed = sys.argv[1:]
file = pathlib.Path(path)
file.write_text(file.read_text().replace(needle, fixed, 1))
PY
root="$(dirname "$(dirname "$(dirname "$(dirname "${source}")")")")"
test -f "${root}/CMakeLists.txt"
test ! -e "${root}/.git"
build=/tmp/kns-524210/build
cmake -S "${root}" -B "${build}" -G Ninja \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo -DBUILD_TESTING=OFF -DWITH_KCM=OFF \
  -DWITH_NOTIFIER=OFF -DCMAKE_SKIP_RPATH=ON
cmake --build "${build}" --target kns-backend
plugin="$(find "${build}" -name kns-backend.so -print)"
test "$(printf '%s\n' "${plugin}" | wc -l)" -eq 1
patchelf --set-rpath /usr/lib64/plasma-discover "${plugin}"
install -m 0644 "${plugin}" "/tmp/kns-524210/out/kns-backend-${nevra}.so"
echo "${nevra}" > /tmp/kns-524210/out/nevra
if [[ -d /out ]]; then
  cp -a /tmp/kns-524210/out/. /out/
fi
