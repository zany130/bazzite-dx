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
enable-gaze-polkit: (_gaze-pam "enable" "polkit-1")

# Restore password authentication without deleting enrolled faces
[group('system')]
disable-gaze-polkit: (_gaze-pam "disable" "polkit-1")

# Check Bitwarden's host policy and show the remaining desktop preference
[group('system')]
setup-bitwarden-polkit:
    pkaction --action-id com.bitwarden.Bitwarden.unlock --verbose
    @echo 'Bitwarden Desktop → Settings → Security → Unlock with system authentication. Keep SSH key approval enabled.'

# Enable confirmed Gaze authentication for sudo (including askpass)
[group('system')]
enable-gaze-sudo: (_gaze-pam "enable" "sudo")
    sudo -k

# Restore the original sudo PAM stack and invalidate the current sudo timestamp
[group('system')]
disable-gaze-sudo: (_gaze-pam "disable" "sudo")
    sudo -k

# Keep the original Fedora password stack below two user-scoped auth lines.
_gaze-pam action service:
    #!/usr/bin/bash
    set -eu
    action={{quote(action)}}
    service={{quote(service)}}
    [[ $action == enable || $action == disable ]]
    case "$service" in sudo|polkit-1) ;; *) exit 1 ;; esac
    if [[ $action == enable ]]; then
        [[ $(getenforce) == Enforcing ]]
        [[ $(gaze config get auth.require_confirmation_elevation) == true ]] || {
            echo "Enable elevation confirmation in Gaze first." >&2
            exit 1
        }
        [[ $(gaze config get auth.abort_if_ssh) == true ]]
        echo "Keep Gaze elevation confirmation on. Turning it off allows face-only approval."
        gaze test
    fi
    sudo bash -eu -s -- "$action" "$service" <<'PAM'
    file=/etc/pam.d/$2
    vendor=/usr/lib/pam.d/$2
    [[ ! -L $file && $SUDO_UID -ge 1000 ]]
    src=$file
    origin=local
    if [[ ! -f $file ]]; then
        [[ $1 == enable ]] || exit 0
        src=$vendor
        origin=vendor
    fi
    tmp=$(mktemp /etc/pam.d/.gaze.XXXXXX)
    trap 'rm -f "$tmp"' EXIT
    if grep -q '^# bazzite-dx-gaze ' "$src"; then
        read -r _ marker origin owner digest < "$src"
        [[ $marker == bazzite-dx-gaze && $owner == "$SUDO_UID" ]]
        expected=$(printf 'auth [success=ignore default=1] pam_succeed_if.so quiet service = %s uid = %s\nauth sufficient pam_gaze.so' "$2" "$owner")
        [[ $(sed -n '2,3p' "$src") == "$expected" ]] || { echo "Review edits in $src" >&2; exit 1; }
        tail -n +4 "$src" > "$tmp"
        [[ $(sha256sum < "$tmp") == "$digest  -" ]] || { echo "Review edits in $src" >&2; exit 1; }
        if [[ $origin == vendor ]]; then
            [[ -f $vendor ]]
            if [[ $1 == disable ]]; then rm "$file"; exit 0; fi
            cp "$vendor" "$tmp"
        fi
    elif [[ $1 == disable ]]; then
        exit 0
    else
        cp "$src" "$tmp"
    fi
    if [[ $1 == enable ]]; then
        [[ $(awk 'tolower($1) ~ /^-?auth$/ || $1 ~ /^@/ {print $1,$2,$3}' "$tmp") =~ ^auth\ (include|substack)\ system-auth$ ]]
        shared=/etc/pam.d/system-auth
        [[ -f $shared ]] || shared=/usr/lib/pam.d/system-auth
        awk '
            /^[[:space:]]*#/ {next}
            /^[[:space:]]*@/ || /\\[[:space:]]*$/ {exit 1}
            tolower($1) ~ /^-?auth$/ {
                if (deny) exit 1
                if ($2=="required" && $3=="pam_deny.so") {deny=1; next}
                if ($2=="required" && $3~/^pam_(env|faildelay)\.so$/) next
                if ($2=="sufficient" && $3=="pam_unix.so") {password=1; next}
                if ($2=="sufficient" && $3~/^pam_(sss|fprintd|systemd_home)\.so$/) next
                if ($2=="optional" && $3~/^pam_(gnome_keyring|kwallet5|oo7)\.so$/) next
                if ($2=="[default=1" && $3=="ignore=ignore" && $4=="success=ok]" && $5~/^pam_(usertype|localuser)\.so$/) next
                exit 1
            }
            END {if (!password) exit 1}
        ' "$shared" || { echo "Unsupported PAM stack in $shared" >&2; exit 1; }
        digest=$(sha256sum < "$tmp")
        sed -i "1i# bazzite-dx-gaze $origin $SUDO_UID ${digest%% *}\\nauth [success=ignore default=1] pam_succeed_if.so quiet service = $2 uid = $SUDO_UID\\nauth sufficient pam_gaze.so" "$tmp"
    fi
    chmod --reference="$src" "$tmp"
    mv -f "$tmp" "$file"
    restorecon "$file"
    PAM
