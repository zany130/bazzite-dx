"""Exercise the shipped Gaze recipes and PAM helper in a private directory."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
USR = ROOT / "system_files/usr"
HELPER = USR / "libexec/gaze-elevation"
STACK = "#%PAM-1.0\nauth include system-auth\naccount include system-auth\nsession required pam_limits.so\n"


class GazeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.local = Path(temp.name)
        self.vendor = self.local / "vendor"
        self.vendor.mkdir()
        (self.local / "sudo").write_text(STACK)
        (self.vendor / "polkit-1").write_text(STACK)
        self.shared = self.local / "system-auth"
        self.shared.write_text("auth sufficient pam_unix.so\nauth required pam_deny.so\n")
        self.helper = self.local / "helper"
        script = HELPER.read_text().replace("/etc/pam.d", str(self.local)).replace(
            "/usr/lib/pam.d", str(self.vendor)).replace("$EUID", "0").replace(
            "export PATH=", f"export PATH={self.local}:")
        self.helper.write_text(script)
        for name, body in {
            "getenforce": 'echo "${MODE:-Enforcing}"',
            "restorecon": "true",
            "busctl": """echo '{"type":"as","data":[]}'""",
            "gaze": """case "$3" in
                auth.require_confirmation_elevation) echo "${CONFIRM:-true}" ;;
                auth.ssh_trusted_hosts) echo '[]' ;;
                security.level) echo maximum ;;
                cameras.*) echo camera ;;
                *) echo true ;;
            esac""",
        }.items():
            tool = self.local / name
            tool.write_text("#!/bin/bash\n" + body + "\n")
            tool.chmod(0o755)

    def invoke(self, action, service, success=True, **env):
        result = subprocess.run(["bash", "-p", self.helper, action, service],
                                env={"SUDO_UID": "1000", "PAM_SERVICE": service, **env},
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_scoped_opt_in_and_recovery(self):
        ssh = self.local / "sshd"
        ssh.write_text(STACK)
        for service in ("sudo", "polkit-1"):
            self.invoke("enable", service)
            self.invoke("enable", service)
            stack = (self.local / service).read_text()
            self.assertTrue(stack.endswith(STACK))
            self.assertEqual(stack.count("auth sufficient pam_gaze.so"), 1)
            self.invoke("guard", service)
            self.invoke("guard", service, False, CONFIRM="false")
            self.invoke("guard", service, False, MODE="Permissive")
            self.invoke("guard", service, False, PAM_RHOST="remote")
            self.invoke("enable", service, False, SUDO_UID="1001")
        self.invoke("guard", "sudo", False, SUDO_PROMPT="custom")
        self.invoke("enable", "sshd", False)
        self.assertEqual(ssh.read_text(), STACK)
        self.invoke("disable", "sudo")
        self.assertEqual((self.local / "sudo").read_text(), STACK)
        self.invoke("guard", "polkit-1")
        self.invoke("disable", "polkit-1")
        self.assertFalse((self.local / "polkit-1").exists())

    def test_changed_policy_and_unavailable_daemon(self):
        self.invoke("enable", "sudo", False, CONFIRM="false")
        self.invoke("enable", "sudo")
        (self.local / "gaze").rename(self.local / "offline")
        self.invoke("guard", "sudo", False)
        (self.local / "offline").rename(self.local / "gaze")
        self.shared.write_text("auth required pam_faillock.so preauth\n" + self.shared.read_text())
        self.invoke("guard", "sudo", False)
        self.invoke("enable", "polkit-1", False)
        self.invoke("disable", "sudo")
        self.assertEqual((self.local / "sudo").read_text(), STACK)

    def test_legacy_migration_and_manual_edits(self):
        import hashlib
        digest = hashlib.sha256(STACK.encode()).hexdigest()
        sudo = self.local / "sudo"
        sudo.write_text(f"# bazzite-dx-gaze local 1000 {digest}\n"
                        "auth [success=ignore default=2] pam_succeed_if.so quiet uid = 1000\n"
                        "auth [success=ignore default=1] pam_exec.so quiet /usr/libexec/bazzite-dx-gaze guard\n"
                        "auth sufficient pam_gaze.so\n" + STACK)
        self.invoke("enable", "sudo")
        self.assertIn("gaze-elevation guard sudo", sudo.read_text())
        sudo.write_text(sudo.read_text() + "# changed\n")
        self.invoke("guard", "sudo", False)
        self.invoke("disable", "sudo", False)

    def test_recipes_imported_once(self):
        stage = (ROOT / "build_files/stages/08-services.sh").read_text()
        start = stage.index("gaze_just_import=")
        registration = stage[start:stage.index("\nfi", start) + 3]
        justfile = self.local / "justfile"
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

    def test_kde_recipes_use_upstream_helper(self):
        recipes = (USR / "share/ublue-os/just/87-bazzite-gaze.just").read_text()
        self.assertIn("enable-gaze-lockscreen:\n    gaze test\n    sudo gaze-kde-pam enable --force", recipes)
        self.assertIn("disable-gaze-lockscreen:\n    sudo gaze-kde-pam disable", recipes)
        self.assertNotIn("gaze-kde-pam enable-login", recipes)
        self.assertIn("    gaze config\n    gaze setup", recipes)
        self.assertNotIn("bazzite-dx-gaze", recipes)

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
        fallback = self.local / "password-requested"
        for service in ("polkit-1", "sudo"):
            self.invoke("enable", service)
            block = (self.local / service).read_text().splitlines()[1:4]
            for user, guard, face, expect_password in [
                (uid, "true", "permit", False),
                (uid + 1, "true", "permit", True),
                (uid, "false", "permit", True),
                (uid, "true", "deny", True),
            ]:
                fallback.unlink(missing_ok=True)
                rules = ("\n".join(block) + "\n").replace("uid = 1000", f"uid = {user}")
                rules = rules.replace(f"/usr/libexec/gaze-elevation guard {service}", f"/bin/{guard}")
                rules = rules.replace("pam_gaze.so", f"pam_{face}.so")
                # Observe dispatch directly. Restricted sandbox audit failures
                # can change the overall result even for pam_permit alone.
                (self.local / service).write_text(rules + f"auth required pam_exec.so quiet /bin/touch {fallback}\n"
                                      "auth required pam_deny.so\n")
                handle = c.c_void_p()
                conv = (c.c_void_p * 2)()
                self.assertEqual(start(service.encode(), account, c.byref(conv),
                                       bytes(self.local), c.byref(handle)), 0)
                status = pam.pam_authenticate(handle, 0)
                pam.pam_end(handle, status)
                self.assertEqual(fallback.exists(), expect_password, rules)
                if expect_password:
                    self.assertNotEqual(status, 0)
