# vim: set ft=make :

# Reboot once into Fedora shim / GRUB without changing the default boot order
[group("system")]
boot-grub:
    /usr/bin/boot-grub

# Add a non-Steam shortcut to reboot once into GRUB (useful with rEFInd)
[group("system")]
setup-boot-grub-steam:
    command -v steam
    sudo visudo -cf /usr/share/ublue-os/boot-grub.sudoers
    sudo install -m 0440 /usr/share/ublue-os/boot-grub.sudoers /etc/sudoers.d/boot-grub
    touch /tmp/addnonsteamgamefile
    steam "steam://addnonsteamgame/%2Fusr%2Fbin%2Fboot-grub"
