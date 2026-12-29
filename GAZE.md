# Confirmed face authentication for Polkit and Bitwarden

The image includes [Gaze](https://gaze.gundulabs.com/main/guide/installation.html)
and the [Bitwarden Linux unlock policy](https://github.com/bitwarden/clients/blob/e941fc449b48b452bdf1164ca508bd5d95c7f53d/apps/desktop/resources/com.bitwarden.desktop.policy).
No face or password is stored in the image. The feature is off until enabled.

## Setup on KDE

Use your regular desktop account. Keep a working password and a terminal open
while testing. The defaults target the Lenovo Performance Camera (17ef:4839)
by USB ID, with both RGB and IR, maximum security, liveness checks and
TPM-encrypted templates. The initial model downloads require internet access.
If the IR sensor or emitter fails, check `gaze doctor` and the two camera
selectors in `/etc/gaze/config.toml`. Do not enroll OBS or another virtual camera.

1. Run `ujust setup-gaze` to start the daemon, enroll a profile named
   `default` and test recognition. This does not enable any PAM service.
   For an existing enrollment use `gaze test` instead of adding it again.
2. Run `ujust enable-gaze-polkit`. A fresh test must succeed first.
   This adds a local Polkit PAM override for the invoking account only.
3. Run `ujust setup-bitwarden-polkit` to check the host policy. In
   Bitwarden Desktop select **Settings → Security → Unlock with system
   authentication**. Keep the master password or PIN requirement on restart
   and keep SSH key authorization prompts enabled. The recipe does not modify
   your vault, SSH agent or private preferences. Test by locking the vault
   without logging out, then choosing system authentication.

## What to expect

For a fresh Polkit challenge Gaze scans first. **Review the action and wait
for the face verification message before clicking OK with the field empty.**
Cancel anything unexpected. Recognition alone should not grant access.
A failed scan goes to the existing password stack. This is the upstream
[confirmation flow](https://gaze.gundulabs.com/main/guide/configuration.html),
not a dedicated button that starts the camera. A compromised desktop or
authentication agent can undermine this confirmation. Keep password-only
authentication if you need stronger assurance.

This applies to all Polkit challenges for the selected identity. Applications
can have existing rules that allow or temporarily cache authorization.
Bitwarden's action uses `auth_self` without caching. Its vault unlock does
not replace individual SSH signing approvals. Ordinary sudo, sudo askpass,
SSH, login, screen lock and KWallet keep their existing authentication.
An open remote session may cause Gaze to fall back to a password.

Do not select Gaze's global authselect profile or install its desktop
integration helpers. Each build selects the latest base Gaze RPM from the official
Gundu Labs Fedora repository. DNF verifies the signed metadata and RPM.
The repository is disabled by default and limited to `gaze`. Dependencies
come from the normal image repositories before the Gaze-only transaction
skips the greeter policy scriptlet. Check the installed version with `rpm -q gaze`.
No SELinux exceptions are added. A failed guard skips the face path. Setup
refuses unknown PAM layouts, mandatory factors and lockout modules. Review
those manually rather than removing existing protections. A local PAM file
shadows the vendor file. Recheck after Polkit updates and disable/re-enable
to refresh a copied vendor stack. Restart gazed after configuration changes. Enablement and every face attempt
check both the file and the running daemon. If the daemon cannot confirm safe
settings, the face option stays unavailable.

## Validation and recovery

- Check `getenforce` reports Enforcing. In a fresh desktop session, try
  `pkexec /usr/bin/id -u`. Wait without confirming, then cancel. No root
  output should appear. Repeat and confirm deliberately. Expect 0 only
  after approval. Use a new session if an existing authorization is cached.
- Test an unplugged camera, a failed match and a typed password. Check
  `journalctl -u gazed` and SELinux denials if the face path is unavailable.
  Verify a fresh sudo prompt still uses the original factors and compare
  SSH and shared PAM files with the prior deployment.
- Run `ujust disable-gaze-polkit` before rolling back or removing Gaze.
  This restores the original local service or removes the generated vendor
  copy. It refuses to discard manual edits. In that case review
  `/etc/pam.d/polkit-1` and remove only the managed header and three auth
  lines. Normal sudo is independent of this file.
- To remove enrollment too, use `gaze remove-face default` before
  `sudo systemctl disable --now gazed.service`. Turn off Bitwarden system
  authentication in its desktop settings if desired.
