# Configure an IR webcam and enroll a face; does not activate PAM
[group('system')]
setup-howdy:
    sudo /usr/libexec/bazzite-dx-howdy setup

# Opt in to face authentication on the Plasma lock screen only
[group('system')]
enable-howdy:
    sudo /usr/libexec/bazzite-dx-howdy enable

# Remove the managed lock-screen PAM rule without deleting face models
[group('system')]
disable-howdy:
    sudo /usr/libexec/bazzite-dx-howdy disable
