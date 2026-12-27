# vim: set ft=make :

# Reboot once into Fedora shim / GRUB without changing the default boot order
[group("system")]
boot-grub:
    /usr/bin/boot-grub

# Add a non-Steam shortcut to reboot once into GRUB (useful with rEFInd)
[group("system")]
setup-boot-grub-steam:
    #!/usr/bin/bash
    set -euo pipefail
    if ! command -v steam >/dev/null; then
        echo "Steam is not installed." >&2
        exit 1
    fi

    echo "Allowing wheel users to run only the argument-free boot-grub helper without a password."
    sudo /usr/bin/bash -p -c '
        set -euo pipefail
        export PATH=/usr/sbin:/usr/bin
        umask 077
        tmp=$(mktemp /etc/sudoers.d/.boot-grub.XXXXXX)
        trap "rm -f -- \"$tmp\"" EXIT
        printf "%s\n" "%wheel ALL=(root) NOSETENV: NOPASSWD: /usr/bin/boot-grub \"\"" > "$tmp"
        chmod 0440 "$tmp"
        visudo -cf "$tmp"
        mv -fT "$tmp" /etc/sudoers.d/boot-grub
    '

    echo "Adding /usr/bin/boot-grub as a Non-Steam game"
    touch /tmp/addnonsteamgamefile
    steam "steam://addnonsteamgame/%2Fusr%2Fbin%2Fboot-grub"
