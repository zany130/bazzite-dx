# Optional Howdy face unlock

The image installs Howdy, its system Python dlib dependency, offline models and the SELinux policy from [alvarogarinf/howdy](https://copr.fedorainfracloud.org/coprs/alvarogarinf/howdy/). The build leaves the COPR disabled outside its isolated install transaction and explicitly requires RPM package signature verification with DNF5. It checks that all four RPMs match the base Fedora release, that Python imports work, that the PAM module/policy payload exist and that the package transaction did not change PAM files. The COPR's project signing key is used through the normal HTTPS repository configuration; there is no separately pinned key fingerprint.

## Set up

From Plasma, with a working IR camera (not the regular color camera):

1. Run `v4l2-ctl --list-devices` and `ls -l /dev/v4l/by-path/` to identify the IR video capture node. Use the persistent capture symlink rather than /dev/videoN.
2. Run `ujust setup-howdy`, enter the stable IR path and follow enrollment instructions. This does not enable any PAM service. Your biometric template is stored locally under /etc/howdy/models and is readable by your account and root, not deliberately made world-readable.
3. Run `sudo howdy test` from your desktop to verify recognition; close the preview before proceeding. Consult /usr/share/doc/howdy/README.fedora if the camera is dark or the test fails. Do not disable SELinux or bypass its policy.
4. Keep an authenticated root terminal open. Run `ujust enable-howdy` to opt in to **the Plasma lock screen only**. Confirm that you use password-only authentication and understand the risk. The recipe refuses unrecognized or MFA/lockout PAM stacks rather than skipping a mandatory factor.
5. Lock the screen, test face unlock, then cover or unplug the camera and verify password fallback. Check `sudo` still requires its normal authentication. Only close your root terminal after both lock-screen tests pass.

Howdy is a convenience feature, not a Windows Hello security equivalent. A similar face or photograph might fool it. The managed rule is a password alternative, not an additional factor. This recipe does not support mandatory MFA/lockout policies or custom PAM profiles, and does not change sudo, SSH, shared authselect files, SDDM, Plasma Login Manager, LUKS, or Steam Game Mode. Face unlock does not supply the KWallet password. The opt-in lock-screen PAM service is system-wide, although models are per account.

## Disable and troubleshoot

Run `ujust disable-howdy`. This removes only the managed rule; it keeps your other PAM changes and enrolled models. If the recipe created a vendor override and its remaining contents match the vendor file, it removes the override; otherwise it preserves the local configuration for review. If locked out, use your open root shell or a virtual console and run `/usr/libexec/bazzite-dx-howdy disable` as root. Disable before switching to an image without Howdy.

To delete your enrolled face separately, run `sudo howdy clear`. This is intentional and is not part of disabling the lock screen.

Check `getenforce` and `sudo semodule -l | grep howdy`. If the policy was not loaded by the RPM on a booted deployment, review the package instructions before installing the shipped module manually; the enable recipe refuses to proceed without it. Use `sudo ausearch -m avc -ts recent` to diagnose denials. Never set SELinux permissive just to enable Howdy.

Recheck the opt-in PAM override after major Fedora/Plasma updates. If you enroll another model directly with Howdy, ensure the template remains root-owned with a read-only ACL for your account.

## Verification

- The PR image build performs the isolated signed RPM transaction and native dependency checks; the normal CI build also runs bootc container lint.
- The setup regression suite checks PAM rule insertion, idempotency, removal, and rejection of unsafe authentication stacks.
- Actual camera recognition, SELinux policy loading after boot, password fallback and lock-screen unlock must be tested on real hardware. See the setup steps above.
