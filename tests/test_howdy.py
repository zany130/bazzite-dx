"""Check opt-in lock-screen PAM changes without touching host authentication."""

import importlib.machinery
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "system_files/usr/libexec/bazzite-dx-howdy"
loader = importlib.machinery.SourceFileLoader("howdy_setup", str(HELPER))
spec = importlib.util.spec_from_loader(loader.name, loader)
howdy = importlib.util.module_from_spec(spec)
loader.exec_module(howdy)

PAM = (
    "#%PAM-1.0\n"
    "auth [success=done ignore=ignore default=bad] pam_selinux_permit.so\n"
    "auth substack password-auth\n"
    "-auth optional pam_kwallet5.so\n"
    "account include password-auth\n"
    "session include password-auth\n"
)
PASSWORD = "auth sufficient pam_unix.so\nauth required pam_deny.so\n"


class HowdyTest(unittest.TestCase):
    def resolve(self, name):
        return {"password-auth": PASSWORD}[name]

    def test_insert_after_selinux_and_preserve_password(self):
        updated = howdy.enable_text(PAM, self.resolve)
        self.assertEqual(updated.replace(howdy.RULE, ""), PAM)
        self.assertLess(updated.index("pam_selinux_permit.so"), updated.index(howdy.RULE))
        self.assertLess(updated.index(howdy.RULE), updated.index("auth substack password-auth"))
        self.assertEqual(howdy.enable_text(updated, self.resolve), updated)

    def test_without_selinux_permit(self):
        original = "#%PAM-1.0\nauth substack password-auth\n"
        self.assertEqual(howdy.enable_text(original, self.resolve),
                         "#%PAM-1.0\n" + howdy.RULE + "auth substack password-auth\n")

    def test_disable_preserves_unrelated_changes(self):
        updated = howdy.enable_text(PAM, self.resolve)
        updated += "# unrelated local change\nauth optional pam_howdy.so\n"
        self.assertEqual(howdy.disable_text(updated),
                         PAM + "# unrelated local change\nauth optional pam_howdy.so\n")
        self.assertEqual(howdy.disable_text(PAM), PAM)

    def test_refuses_mfa_and_lockout_in_nested_stack(self):
        for module in ("pam_u2f.so", "pam_google_authenticator.so",
                       "pam_faillock.so", "pam_exec.so", "pam_howdy.so"):
            with self.subTest(module=module), self.assertRaises(ValueError):
                howdy.enable_text(PAM, lambda _: PASSWORD + f"auth required {module}\n")

    def test_refuses_direct_mfa(self):
        with self.assertRaises(ValueError):
            howdy.enable_text(PAM + "auth required pam_u2f.so\n", self.resolve)

    def test_refuses_missing_password_and_cycle(self):
        with self.assertRaises(ValueError):
            howdy.enable_text(PAM, lambda _: "auth required pam_deny.so\n")
        with self.assertRaises(ValueError):
            howdy.enable_text(PAM, lambda _: "auth substack password-auth\n")

    def test_installation_is_isolated_signed_and_inactive(self):
        stage = (ROOT / "build_files/stages/05-copr-packages.sh").read_text()
        self.assertIn("copr_install_isolated alvarogarinf/howdy", stage)
        self.assertIn("--setopt=pkg_gpgcheck=1", stage)
        self.assertIn('"${howdy_repo_id}.pkg_gpgcheck=1"', stage)
        self.assertIn("howdy howdy-data howdy-selinux python3-dlib", stage)
        self.assertIn("Howdy installation changed PAM configuration unexpectedly", stage)
        self.assertNotIn("setenforce", stage)
        self.assertNotIn("pam_howdy.so #", stage)

    def test_recipes_are_separate_and_only_lock_screen(self):
        recipe = (ROOT / "system_files/usr/share/ublue-os/just/87-bazzite-howdy.just").read_text()
        for action in ("setup", "enable", "disable"):
            self.assertIn(f"{action}-howdy:", recipe)
            self.assertIn(f"sudo /usr/libexec/bazzite-dx-howdy {action}", recipe)
        self.assertFalse((ROOT / "system_files/etc/pam.d/kde").exists())
        self.assertFalse((ROOT / "system_files/etc/pam.d/sudo").exists())


if __name__ == "__main__":
    unittest.main()
