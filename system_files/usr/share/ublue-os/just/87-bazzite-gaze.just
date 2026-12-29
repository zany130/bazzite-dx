# Start Gaze and enroll the current desktop user without changing PAM
[group('system')]
setup-gaze:
    sudo /usr/libexec/bazzite-dx-gaze start
    gaze add-face default
    gaze test

# Verify recognition, then enable confirmed face authentication for Polkit
[group('system')]
enable-gaze-polkit:
    gaze test
    sudo /usr/libexec/bazzite-dx-gaze enable

# Restore password authentication without deleting enrolled faces
[group('system')]
disable-gaze-polkit:
    sudo /usr/libexec/bazzite-dx-gaze disable

# Check Bitwarden's host policy and show the remaining desktop preference
[group('system')]
setup-bitwarden-polkit:
    pkaction --action-id com.bitwarden.Bitwarden.unlock --verbose
    @echo 'Bitwarden Desktop → Settings → Security → Unlock with system authentication. Keep SSH key approval enabled.'
