# Start Gaze and enroll the current desktop user without changing PAM
[group('system')]
setup-gaze:
    test "$(getenforce)" = Enforcing
    sudo systemctl enable --now gazed.service
    gaze config
    gaze setup

# Enable hands-free KDE lock-screen face authentication
[group('system')]
enable-gaze-lockscreen:
    gaze test
    sudo gaze-kde-pam enable --force

# Disable lock-screen face authentication without removing enrollment
[group('system')]
disable-gaze-lockscreen:
    sudo gaze-kde-pam disable

# Verify recognition, then enable confirmed face authentication for Polkit
[group('system')]
enable-gaze-polkit:
    gaze test
    sudo /usr/libexec/gaze-elevation enable polkit-1

# Restore password authentication without deleting enrolled faces
[group('system')]
disable-gaze-polkit:
    sudo /usr/libexec/gaze-elevation disable polkit-1

# Check Bitwarden's host policy and show the remaining desktop preference
[group('system')]
setup-bitwarden-polkit:
    pkaction --action-id com.bitwarden.Bitwarden.unlock --verbose
    @echo 'Bitwarden Desktop → Settings → Security → Unlock with system authentication. Keep SSH key approval enabled.'

# Enable confirmed Gaze authentication for sudo (including askpass)
[group('system')]
enable-gaze-sudo:
    @echo 'Only enable with trusted local processes and askpass helpers. Sudo caching remains unchanged; see GAZE.md.'
    gaze test
    sudo /usr/libexec/gaze-elevation enable sudo
    sudo -k

# Restore the original sudo PAM stack and invalidate the current sudo timestamp
[group('system')]
disable-gaze-sudo:
    sudo /usr/libexec/gaze-elevation disable sudo
    sudo -k
