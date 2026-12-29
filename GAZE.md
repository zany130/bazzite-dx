# Gaze face authentication on KDE

The image includes [Gaze](https://gaze.gundulabs.com/main/guide/installation.html)
and the [Bitwarden Linux unlock policy](https://github.com/bitwarden/clients/blob/e941fc449b48b452bdf1164ca508bd5d95c7f53d/apps/desktop/resources/com.bitwarden.desktop.policy).
The full KDE integration is installed: `gaze`, `gaze-gui` and `gaze-kde`.
Open **Gaze** or **Gaze Settings** from the application menu, or **Gaze**
under System Administration in KDE System Settings. No face or password
is stored in the image. Authentication is opt-in.

## Setup on KDE

Use your regular desktop account. Keep a working password and a terminal open
while testing. The image keeps Gaze's upstream defaults. The initial model
downloads require internet access.

1. Run `ujust setup-gaze` to start the daemon and open `gaze config` on
   your machine. Choose your physical camera, review and save the settings,
   then follow the native `gaze setup` enrollment and recognition test. Avoid virtual cameras
   such as OBS. Setup leaves PAM alone.
   For Polkit or sudo, select maximum security, RGB and IR cameras, and
   IR liveness before enrolling. Keep liveness, TPM template encryption,
   elevation confirmation and SSH blocking on, with no fallback cameras
   or trusted SSH hosts. Changing models may require re-enrollment.
   For an existing enrollment use `gaze test` instead of adding it again.
   You can also manage enrollment using the graphical app or KDE settings.
   Run `ujust enable-gaze-lockscreen` to enable hands-free lock-screen unlock
   or turn on Lock Screen in Gaze's KDE settings. Password unlock remains
   available. Keep `require_confirmation_lock_screen = false` for hands-free
   unlock; KDE's biometric slot cannot accept post-match confirmation.
   To turn it off, run `ujust disable-gaze-lockscreen` or use the KCM switch.
   Gaze's official helper manages the PAM changes. See the
   [KDE guide](https://gaze.gundulabs.com/v0.7.0/guide/kde.html).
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
not replace individual SSH signing approvals. Sudo and sudo askpass keep
their existing authentication unless separately enabled below. SSH, login and KWallet are unchanged by default. Lock-screen authentication is a separate opt-in.
An open remote session may cause Gaze to fall back to a password.

Do not select Gaze's global authselect profile. DNF selects the Gaze, GUI
and KDE RPMs from the official Gundu Labs Fedora repository. DNF
verifies the signed metadata and RPMs. The repository is disabled by default
and limited to those three packages. Dependencies come from the normal image
repositories. Gaze scriptlets are skipped during the image build so no PAM
services are modified or greeter policies installed automatically.
Check versions with `rpm -q gaze gaze-gui gaze-kde`.
No SELinux exceptions are added. A failed guard skips the face path. Setup
refuses unknown PAM layouts, mandatory factors and lockout modules. Review
those manually rather than removing existing protections. A local PAM file
shadows the vendor file. Recheck after Polkit or sudo updates and disable/re-enable
to refresh a copied vendor stack. Restart gazed after configuration changes. For Polkit and sudo, the small `gaze-elevation` shell helper checks the live
settings through Gaze's CLI and skips face authentication if confirmation
is disabled or unavailable. These services need individual PAM overrides
because the Fedora authselect profile changes shared authentication.

**Upgrading from #353 or #354:** run the enable recipe again for each
previously enabled service to replace its old Python guard. Until then
the old PAM entries fall back to passwords. The disable recipes also
recognize those old entries.

## Optional sudo and askpass

**Only enable this if you trust the local processes and askpass helper.** Gaze
requires a response after a face match, but a program controlling a terminal
or askpass can supply that response itself. This is not a trusted human-presence
check against an untrusted AI agent or other process running as your user.
Keep sudo password-only if that is your security requirement.

After enrollment, run `ujust enable-gaze-sudo`. This independently enables
Gaze in the `sudo` PAM service for your account and clears the current sudo
timestamp. No sudoers rules, SSH settings, shared PAM profiles, or SELinux
policies are changed. The normal sudo account and session checks still run.
A failed or declined face attempt falls through to the Fedora password stack.
Custom PAM stacks with mandatory factors or lockout modules are refused.

With [Gaze 0.7.0's sequential PAM flow](https://github.com/GunduLabs/gaze/blob/v0.7.0/crates/pam-gaze/src/auth.rs)
and [its confirmation implementation](https://github.com/GunduLabs/gaze/blob/v0.7.0/crates/pam-gaze/src/core/mod.rs):

- With a controlling terminal, wait for the match message, then press Enter
  to confirm or Esc to decline. This also applies to `sudo -A` if a terminal
  is attached: Gaze prefers the terminal over the graphical helper.
- With no controlling terminal, Gaze requests a visible PAM response of
  `yes`. [Sudo forwards this prompt to askpass](https://github.com/sudo-project/sudo/blob/main/src/conversation.c)
  with explicit `-A`. Type `yes` only after reading the face verification
  prompt. Cancellation or an incompatible helper must not be treated as
  confirmation. A helper that cancels the entire PAM conversation may require
  a fresh invocation for password fallback. Never use an askpass helper
  that automatically answers or caches confirmation responses. An actual
  graphical test on Bazzite is still required. When sudo exports a custom
  prompt override to PAM, the face path is skipped. A custom
  `pam_askpass_service` may use a different PAM stack; `sudo-i` is not managed.
  The guard also refuses sudo when the live daemon reports it as an internal
  Gaze client (which uses a different confirmation protocol).
- [Sudo's normal timestamp caching](https://man7.org/linux/man-pages/man5/sudoers.5.html)
  is unchanged. A valid timestamp, NOPASSWD rule, or other existing exemption
  can authorize a command without calling PAM. This means neither a scan nor
  a confirmation happens for those requests. Do not enable sudo's optional
  `noninteractive_auth` setting with Gaze (which can read the terminal
  directly). This integration does not change that setting or the timeout.

### Test sudo separately

Keep an authenticated root terminal available for recovery. Use an innocuous
command such as `id -u` and your existing graphical askpass helper:

1. Run `sudo -k`, then `sudo /usr/bin/id -u`. Decline the face prompt and
   verify password fallback. Repeat with a confirmed match; expect `0`.
2. Run `sudo -k` and then `setsid --wait sudo -k -A /usr/bin/id -u`
   from your KDE session with `SUDO_ASKPASS` already configured. The helper
   must display the actual face confirmation prompt. Cancel or enter a value
   other than `yes` and verify no root output without a password. Repeat
   with `yes`, then test a failed match with password fallback.
3. Immediately repeat ordinary sudo in the same terminal after a successful
   authentication, and check whether existing caching applies. Invalidate
   the timestamp using `sudo -k` before each fresh test. With default
   noninteractive-auth settings, fresh `sudo -k -n /usr/bin/id -u` fails
   without prompting unless already exempt from authentication.
4. Run `ujust disable-gaze-sudo` to restore the original sudo service without
   affecting Polkit. Verify a fresh sudo prompt requires the original
   authentication. The recipe clears the current timestamp; `sudo -K`
   removes all of your cached sudo credentials.

## Validation and recovery

- Check `gaze-kde-pam status` and `gaze doctor`. Lock your desktop and verify
  both a face match and password fallback with the camera unavailable.
  The official KDE settings also expose optional login-greeter integration;
  leave that off unless you specifically want it.

- Check `getenforce` reports Enforcing. In a fresh desktop session, try
  `pkexec /usr/bin/id -u`. Wait without confirming, then cancel. No root
  output should appear. Repeat and confirm deliberately. Expect 0 only
  after approval. Use a new session if an existing authorization is cached.
- Test an unplugged camera, a failed match and a typed password. Check
  `journalctl -u gazed` and SELinux denials if the face path is unavailable.
  With sudo integration disabled, verify a fresh sudo prompt uses the original
  factors and compare SSH and shared PAM files with the prior deployment.
- Run `ujust disable-gaze-lockscreen`, `ujust disable-gaze-sudo` (if enabled)
  and `ujust disable-gaze-polkit` before rolling back or removing Gaze.
  This restores the original local service or removes the generated vendor
  copy. It refuses to discard manual edits. In that case review
  the affected `/etc/pam.d/polkit-1` or `/etc/pam.d/sudo` and remove only
  the managed header and three auth lines. Use the authenticated root
  terminal if sudo recovery is needed.
- To remove enrollment too, use `gaze remove-face PROFILE` with your enrolled profile name before
  `sudo systemctl disable --now gazed.service`. Turn off Bitwarden system
  authentication in its desktop settings if desired.
