"""Exercise the actual Gaze helper on temporary PAM and config fixtures."""

import copy
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
USR = ROOT / "system_files/usr"
loader = importlib.machinery.SourceFileLoader("gaze", str(USR / "libexec/bazzite-dx-gaze"))
gaze = importlib.util.module_from_spec(importlib.util.spec_from_loader("gaze", loader))
loader.exec_module(gaze)
POLKIT = "#%PAM-1.0\nauth include system-auth\naccount include system-auth\n"
SUDO = ("#%PAM-1.0\nauth include system-auth\naccount include system-auth\n"
        "password include system-auth\nsession optional pam_keyinit.so revoke\n"
        "session required pam_limits.so\nsession include system-auth\n")
SHARED = ("auth required pam_env.so\nauth sufficient pam_unix.so nullok\n"
          "auth required pam_deny.so\n")
CONFIG = """
[auth]
require_confirmation_elevation = true
abort_if_ssh = true
[security]
level = "maximum"
[cameras]
rgb = "usb:1234:5678"
ir = "usb:1234:5678"
[storage]
encrypt_templates = true
[liveness]
enabled = true
ir_model = true
"""


class GazeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        paths = patch.multiple(gaze, LOCAL=root / "local", VENDOR=root / "vendor",
                               CONFIG=root / "config", ENFORCING=root / "enforce")
        paths.start()
        self.addCleanup(paths.stop)
        env = patch.dict(os.environ, {"PAM_SERVICE": "polkit-1"})
        env.start()
        self.addCleanup(env.stop)
        gaze.LOCAL.mkdir()
        gaze.VENDOR.mkdir()
        self.local = gaze.LOCAL / "polkit-1"
        self.vendor = gaze.VENDOR / "polkit-1"
        self.vendor.write_text(POLKIT)
        self.shared = gaze.LOCAL / "system-auth"
        self.shared.write_text(SHARED)
        gaze.CONFIG.write_text(CONFIG)
        gaze.ENFORCING.write_text("1")
        restore = patch.object(gaze, "subprocess")
        self.run = restore.start().run
        self.run.return_value.stdout = json.dumps({"type": "s", "data": [CONFIG]})
        self.pam_internal = []

        def daemon_reply(args, **kwargs):
            if args[-1] == "PamInternal":
                return subprocess.CompletedProcess(args, 0, stdout=json.dumps(
                    {"type": "as", "data": self.pam_internal}))
            return self.run.return_value
        self.run.side_effect = daemon_reply
        self.addCleanup(restore.stop)

    def test_vendor_round_trip_scoped_and_idempotent(self):
        for name in ["sudo", "sshd", "password-auth", "kde"]:
            (gaze.LOCAL / name).write_text("unchanged")
        for _ in range(2):
            gaze.change(True, "1000")
        text = self.local.read_text()
        self.assertTrue(text.endswith(POLKIT))
        self.assertEqual(text.count("pam_gaze.so"), 1)
        self.assertIn("default=2] pam_succeed_if.so quiet uid = 1000", text)
        self.assertIn("default=1] pam_exec.so quiet /usr/libexec/bazzite-dx-gaze guard", text)
        self.assertIn("auth sufficient pam_gaze.so\n", text)
        self.assertEqual(self.shared.read_text(), SHARED)
        for _ in range(2):
            gaze.change(False)
        self.assertFalse(self.local.exists())
        self.assertEqual(self.vendor.read_text(), POLKIT)
        for name in ["sudo", "sshd", "password-auth", "kde"]:
            self.assertEqual((gaze.LOCAL / name).read_text(), "unchanged")

    def test_sudo_opt_in_is_independent_and_restores_vendor(self):
        sudo = gaze.LOCAL / "sudo"
        vendor = gaze.VENDOR / "sudo"
        vendor.write_text(SUDO)
        for name in ("sshd", "sudo-i", "password-auth"):
            (gaze.LOCAL / name).write_text("unchanged")
        gaze.change(True, "1000")
        polkit = self.local.read_text()
        for _ in range(2):
            gaze.change(True, "1000", "sudo")
        self.assertEqual(sudo.read_text(), gaze.managed(SUDO, "vendor", "1000"))
        self.assertEqual(self.local.read_text(), polkit)
        with patch.dict(os.environ, {"PAM_SERVICE": "sudo"}), patch.object(gaze, "check_host"):
            gaze.main("guard")
            self.pam_internal = ["/etc/pam.d/sudo"]
            with self.assertRaisesRegex(ValueError, "internal confirmation"):
                gaze.main("guard")
            self.pam_internal = ["polkit-1"]
            gaze.main("guard")
            with patch.dict(os.environ, {"SUDO_PROMPT": "Password: "}):
                with self.assertRaisesRegex(ValueError, "Custom sudo prompts"):
                    gaze.main("guard")
            vendor.write_text(SUDO + "# updated\n")
            with self.assertRaisesRegex(ValueError, "Updated vendor"):
                gaze.main("guard")
            vendor.write_text(SUDO)
            self.shared.write_text(SHARED + "auth required pam_faillock.so\n")
            with self.assertRaises(ValueError):
                gaze.main("guard")
        for _ in range(2):
            gaze.change(False, service="sudo")
        self.assertFalse(sudo.exists())
        self.assertEqual(vendor.read_text(), SUDO)
        self.assertEqual(self.local.read_text(), polkit)
        for name in ("sshd", "sudo-i", "password-auth"):
            self.assertEqual((gaze.LOCAL / name).read_text(), "unchanged")

    def test_sudo_local_round_trip_and_unsupported_service(self):
        sudo = gaze.LOCAL / "sudo"
        original = SUDO + "# local configuration\n"
        sudo.write_text(original)
        sudo.chmod(0o640)
        gaze.change(True, "1000", "sudo")
        self.assertTrue(sudo.read_text().endswith(original))
        with self.assertRaises(ValueError):
            gaze.change(True, "1001", "sudo")
        gaze.change(False, service="sudo")
        self.assertEqual(sudo.read_text(), original)
        self.assertEqual(sudo.stat().st_mode & 0o777, 0o640)
        sudo.write_text("auth required pam_faillock.so\n" + original)
        with self.assertRaises(ValueError):
            gaze.change(True, "1000", "sudo")
        self.assertFalse(self.local.exists())
        for service in ("sshd", "sudo-i", "../sudo", "system-auth"):
            with self.assertRaises(ValueError):
                gaze.change(True, "1000", service)
            with patch.dict(os.environ, {"PAM_SERVICE": service}), self.assertRaises(ValueError):
                gaze.main("guard")

    def test_guard_uses_current_service_and_live_config(self):
        (gaze.VENDOR / "sudo").write_text(SUDO)
        gaze.change(True, "1000")
        with patch.dict(os.environ, {"PAM_SERVICE": "sudo"}), patch.object(gaze, "check_host"):
            # A managed Polkit file cannot authorize a sudo face path.
            with self.assertRaises(OSError):
                gaze.main("guard")
            gaze.change(True, "1000", "sudo")
            gaze.main("guard")
            self.run.return_value.stdout = json.dumps({"type": "s", "data": [
                CONFIG.replace("require_confirmation_elevation = true",
                               "require_confirmation_elevation = false")]})
            with self.assertRaises(ValueError):
                gaze.main("guard")
        with patch.dict(os.environ, clear=True), self.assertRaises(ValueError):
            gaze.main("guard")

    def test_custom_local_restored(self):
        self.local.write_text(POLKIT + "# personal\n")
        self.local.chmod(0o640)
        gaze.change(True, "1000")
        gaze.change(False)
        self.assertEqual(self.local.read_text(), POLKIT + "# personal\n")
        self.assertEqual(self.local.stat().st_mode & 0o777, 0o640)

    def test_refuse_mfa_lockout_or_unknown_auth(self):
        for extra in ["auth required pam_google_authenticator.so", "auth required pam_faillock.so",
                      "auth include nested", "auth requisite pam_sss.so", "@include common-auth"]:
            self.shared.write_text(SHARED + extra + "\n")
            with self.assertRaises(ValueError):
                gaze.change(True, "1000")
        self.assertFalse(self.local.exists())

    def test_extended_pam_controls_at_enable_and_runtime(self):
        routing = ("auth [default=1 ignore=ignore success=ok] pam_usertype.so isregular\n"
                   "auth [default=1 ignore=ignore success=ok] pam_localuser.so\n")
        self.shared.write_text(routing + SHARED)
        gaze.change(True, "1000")
        with patch.object(gaze, "check_host"):
            gaze.main("guard")
            for rule in (
                "[success=ok new_authtok_reqd=ok ignore=ignore default=bad] pam_sss.so",
                "[success=ok default=die] pam_unix.so",
                "[default=1 ignore=ignore success=ok] pam_sss.so",
                "[success=ok default=bad] pam_localuser.so",
                "REQUIRED pam_sss.so",
            ):
                self.shared.write_text("auth " + rule + "\n" + SHARED)
                with self.assertRaises(ValueError):
                    gaze.main("guard")
                with self.assertRaises(ValueError):
                    gaze.change(True, "1000")
        gaze.change(False)

    def test_recipes_imported_once(self):
        stage = (ROOT / "build_files/stages/08-services.sh").read_text()
        start = stage.index("gaze_just_import=")
        registration = stage[start:stage.index("\nfi", start) + 3]
        justfile = gaze.LOCAL / "justfile"
        justfile.write_text("# existing imports\n")
        for _ in range(2):
            subprocess.run(["bash", "-eu", "-c", registration.replace(
                "/usr/share/ublue-os/justfile", str(justfile))], check=True)
        self.assertEqual(justfile.read_text().splitlines(), [
            "# existing imports", "", 'import "/usr/share/ublue-os/just/87-bazzite-gaze.just"'])
        recipes = (USR / "share/ublue-os/just/87-bazzite-gaze.just").read_text()
        for name in ("setup-gaze", "enable-gaze-polkit", "disable-gaze-polkit", "setup-bitwarden-polkit",
                     "enable-gaze-sudo", "disable-gaze-sudo"):
            self.assertIn(f"\n{name}:\n", recipes)

    def test_unrecognized_local_service_and_missing_password(self):
        self.local.write_text("auth sufficient pam_permit.so\n" + POLKIT)
        with self.assertRaises(ValueError):
            gaze.change(True, "1000")
        with self.assertRaises(ValueError):
            gaze.validate_pam(POLKIT, "auth required pam_deny.so\n")

    def test_refuse_modified_or_other_user(self):
        gaze.change(True, "1000")
        with self.assertRaises(ValueError):
            gaze.change(True, "1001")
        self.local.write_text(self.local.read_text() + "# edit\n")
        with self.assertRaises(ValueError):
            gaze.change(False)

    def test_symlink(self):
        self.local.symlink_to(self.vendor)
        with self.assertRaises(ValueError):
            gaze.change(True, "1000")
        self.assertEqual(self.vendor.read_text(), POLKIT)

    def test_guard_rechecks_stack_and_vendor(self):
        gaze.change(True, "1000")
        with patch.object(gaze, "check_host"):
            gaze.main("guard")
            self.vendor.write_text(POLKIT + "# new\n")
            with self.assertRaises(ValueError):
                gaze.main("guard")
            self.vendor.write_text(POLKIT)
            self.shared.write_text(SHARED + "auth required pam_faillock.so\n")
            with self.assertRaises(ValueError):
                gaze.main("guard")
        gaze.change(False)

    def test_early_deny_blocks_enable_and_runtime(self):
        gaze.change(True, "1000")
        self.shared.write_text("auth required pam_deny.so\n" + SHARED)
        with patch.object(gaze, "check_host"), self.assertRaisesRegex(ValueError, "non-terminal"):
            gaze.main("guard")
        gaze.change(False)
        with self.assertRaisesRegex(ValueError, "non-terminal"):
            gaze.change(True, "1000")
        self.assertFalse(self.local.exists())

    def test_runtime_requires_safe_daemon_reply_even_with_safe_file(self):
        gaze.change(True, "1000")
        unsafe = CONFIG.replace("require_confirmation_elevation = true",
                                "require_confirmation_elevation = false")
        with patch.object(gaze, "check_host"):
            for reply in [json.dumps({"type": "s", "data": [unsafe]}), "invalid"]:
                self.run.return_value.stdout = reply
                with self.assertRaises(ValueError):
                    gaze.main("guard")
            self.run.side_effect = OSError("D-Bus unavailable")
            with self.assertRaises(OSError):
                gaze.main("guard")
        self.assertEqual(self.run.call_args.args[0][-1], "ConfigToml")
        self.assertEqual(self.run.call_args.kwargs["env"], {})

    def test_guard_requires_enforcing(self):
        gaze.ENFORCING.write_text("0")
        with self.assertRaisesRegex(ValueError, "enforcing"):
            gaze.main("guard")

    def test_require_confirmation_and_liveness(self):
        data = tomllib.loads(CONFIG)
        gaze.check_config(data)
        for group, key, value in [
            ("auth", "require_confirmation_elevation", False),
            ("auth", "abort_if_ssh", False), ("auth", "ssh_trusted_hosts", ["localhost"]),
            ("liveness", "enabled", False), ("liveness", "ir_model", False),
            ("security", "level", "medium"), ("storage", "encrypt_templates", False),
            ("cameras", "ir", ""), ("cameras", "fallback", [{}]),
        ]:
            bad = copy.deepcopy(data)
            bad[group][key] = value
            with self.assertRaises(ValueError):
                gaze.check_config(bad)

    def test_bitwarden_policy_has_no_cache(self):
        xml = ET.parse(USR / "share/polkit-1/actions/com.bitwarden.Bitwarden.policy")
        action, = xml.findall("action")
        self.assertEqual(action.get("id"), "com.bitwarden.Bitwarden.unlock")
        self.assertEqual({node.tag: node.text for node in action.find("defaults")},
                         {"allow_any": "no", "allow_inactive": "no", "allow_active": "auth_self"})

    def test_official_repo_disabled_and_scoped(self):
        import configparser
        config = configparser.ConfigParser()
        stage = (ROOT / "build_files/stages/01-repositories.sh").read_text()
        config.read_string(stage.split("gundulabs.repo <<'EOF'\n", 1)[1].split("\nEOF", 1)[0])
        repo = config["gundulabs"]
        self.assertEqual(repo["baseurl"], "https://packages.gundulabs.com/rpm/fedora/$releasever/$basearch")
        self.assertEqual(repo["gpgkey"], "https://packages.gundulabs.com/keys/gundulabs-repo.asc")
        self.assertEqual(repo["includepkgs"], "gaze,gaze-gui,gaze-kde")
        self.assertFalse(repo.getboolean("enabled"))
        self.assertFalse(repo.getboolean("skip_if_unavailable"))
        self.assertTrue(repo.getboolean("pkg_gpgcheck"))
        self.assertTrue(repo.getboolean("repo_gpgcheck"))

    def test_install_leaves_configuration_to_setup(self):
        script = (ROOT / "build_files/stages/04-third-party-packages.sh").read_text()
        self.assertIn("gaze_packages=(gaze gaze-gui gaze-kde)", script)
        self.assertLess(script.index("dnf5 install"), script.index("dnf_install_with_retry gundulabs"))
        self.assertIn('--setopt=tsflags=noscripts "${gaze_packages[@]}"', script)
        for unwanted in ("/etc/gaze", "gaze-kde-pam enable", "authselect select", "nogpgcheck"):
            self.assertNotIn(unwanted, script)

    def test_setup_accepts_stock_camera_before_elevation_checks(self):
        stock = CONFIG.replace('level = "maximum"', 'level = "medium"').replace(
            'ir = "usb:1234:5678"', '').replace('ir_model = true', 'ir_model = false')
        gaze.CONFIG.write_text(stock)
        with patch.object(Path, "lstat", return_value=SimpleNamespace(st_uid=0, st_mode=0o100644)), \
                patch.object(os, "geteuid", return_value=0), patch.dict(os.environ, SUDO_UID="1000"):
            gaze.main("start")
            self.run.assert_called_once_with(
                ["/usr/bin/systemctl", "enable", "--now", "gazed.service"], check=True)
            with self.assertRaises(ValueError):
                gaze.main("enable")
            gaze.ENFORCING.write_text("0")
            with self.assertRaisesRegex(ValueError, "enforcing"):
                gaze.main("start")

    def test_kde_recipes_use_upstream_helper(self):
        recipes = (USR / "share/ublue-os/just/87-bazzite-gaze.just").read_text()
        self.assertIn("enable-gaze-lockscreen:\n    gaze test\n    sudo gaze-kde-pam enable --force", recipes)
        self.assertIn("disable-gaze-lockscreen:\n    sudo gaze-kde-pam disable", recipes)
        self.assertNotIn("gaze-kde-pam enable-login", recipes)

    def test_real_linux_pam_branching_with_stub_match(self):
        # Private PAM config, never touch the runner's real services. Use the
        # actual jump controls, substituting only the guard and face verdict.
        import ctypes as c
        import pwd
        try:
            pam = c.CDLL("libpam.so.0")
            start = pam.pam_start_confdir
        except (AttributeError, OSError):
            self.skipTest("requires Linux-PAM with pam_start_confdir")
        uid = os.getuid()
        account = pwd.getpwuid(uid).pw_name.encode()
        fallback = gaze.LOCAL / "password-requested"
        for service in ("polkit-1", "sudo"):
            for user, guard, face, expect_password in [
                (uid, "true", "permit", False),
                (uid + 1, "true", "permit", True),
                (uid, "false", "permit", True),
                (uid, "true", "deny", True),
            ]:
                fallback.unlink(missing_ok=True)
                rules = gaze.block(user).replace("/usr/libexec/bazzite-dx-gaze guard", f"/bin/{guard}")
                rules = rules.replace("pam_gaze.so", f"pam_{face}.so")
                # Observe dispatch directly. Restricted sandbox audit failures
                # can change the overall result even for pam_permit alone.
                (gaze.LOCAL / service).write_text(rules + f"auth required pam_exec.so quiet /bin/touch {fallback}\n"
                                      "auth required pam_deny.so\n")
                handle = c.c_void_p()
                conv = (c.c_void_p * 2)()
                self.assertEqual(start(service.encode(), account, c.byref(conv),
                                       bytes(gaze.LOCAL), c.byref(handle)), 0)
                status = pam.pam_authenticate(handle, 0)
                pam.pam_end(handle, status)
                self.assertEqual(fallback.exists(), expect_password, rules)
                if expect_password:
                    self.assertNotEqual(status, 0)
