#!/usr/bin/bash
# Test the real selection/reboot logic without touching firmware or rebooting.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../system_files/usr/bin/boot-grub"

uuid=12345678-1234-abcd-9876-123456789abc
other=87654321-4321-abcd-9876-123456789abc
shim="Boot001a* My Bazzite HD(1,GPT,$uuid,0x800,0x80000)/File(\\EFI\\fedora\\shimx64.efi)"
refind="Boot0000* rEFInd HD(1,GPT,$uuid,0x800,0x80000)/File(\\EFI\\refind\\refind_x64.efi)"
foreign="Boot0002* Fedora HD(1,GPT,$other,0x800,0x80000)/File(\\EFI\\fedora\\shimx64.efi)"

findmnt() {
    [[ $* == '--noheadings --output SOURCE --mountpoint /boot/efi' ]] || return 99
    [[ ${mount_ok:-1} == 1 ]] || return 1
    echo /dev/mock-esp
}
lsblk() {
    [[ $* == '--noheadings --nodeps --output PARTUUID /dev/mock-esp' ]] || return 99
    echo "${partuuid:-$uuid}"
}
efibootmgr() {
    if [[ $* == -v ]]; then
        [[ ${read_ok:-1} == 1 ]] || return 1
        printf '%s\n' "$fixture_entries"
    elif [[ $# == 2 && $1 == -n ]]; then
        calls+=("BootNext:$2")
        [[ ${write_ok:-1} == 1 ]] || return 1
    else
        echo "Unexpected efibootmgr arguments: $*" >&2
        return 99
    fi
}
systemctl() {
    [[ $* == reboot ]] || return 99
    calls+=("reboot")
    [[ ${reboot_ok:-1} == 1 ]] || return 1
}

run_case() {
    local name=$1 expected_status=$2 expected_calls=$3 result=0
    calls=()
    boot_grub >/dev/null 2>&1 || result=$?
    if [[ $result != "$expected_status" || ${calls[*]} != "$expected_calls" ]]; then
        printf 'FAIL %s: status=%s calls=%s\n' "$name" "$result" "${calls[*]}" >&2
        exit 1
    fi
    printf 'PASS %s\n' "$name"
}

fixture_entries=$(printf '%s\n' "BootCurrent: 0000" "BootOrder: 0000,001a,0002" "$refind" "$foreign" "$shim")
run_case "select shim on mounted ESP despite rEFInd and another Fedora" 0 "BootNext:001a reboot"
fixture_entries="Boot00AB* Fedora HD(1,GPT,${uuid^^},0x800,0x80000)/\\EFI\\FEDORA\\SHIMX64.EFI"
run_case "legacy efibootmgr path format and uppercase GUID" 0 "BootNext:00AB reboot"
fixture_entries="$refind"
run_case "no shim" 1 ""
fixture_entries="$foreign"
run_case "no shim on this ESP" 1 ""
fixture_entries="${shim/001a\*/001a}"
run_case "inactive entry" 1 ""
fixture_entries="${shim/shimx64.efi/shimx64.efi.bak}"
run_case "wrong loader filename" 1 ""
fixture_entries="${shim/shimx64.efi/grubx64.efi}"
run_case "direct GRUB, not the signed shim chain" 1 ""
fixture_entries=$(printf '%s\n' "$shim" "${shim/001a/002a}")
run_case "multiple active matches fail closed" 1 ""
fixture_entries="$shim"
mount_ok=0 run_case "missing ESP mount" 1 ""
partuuid=invalid run_case "invalid ESP partition identifier" 1 ""
read_ok=0 run_case "cannot read EFI entries" 1 ""
write_ok=0 run_case "cannot write BootNext" 1 "BootNext:001a"
reboot_ok=0 run_case "reboot failure is propagated" 1 "BootNext:001a reboot"

if bash "$(dirname "${BASH_SOURCE[0]}")/../system_files/usr/bin/boot-grub" unexpected >/dev/null 2>&1; then
    echo "FAIL: helper accepted arguments" >&2
    exit 1
fi
echo "PASS argument rejection"
