import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "system_files"
HOOK = SYSTEM / "usr/libexec/lg-buddy-gamescope-hook"


class TestLGBuddyGamingMode(unittest.TestCase):
    def test_hook_preserves_upstream_and_queues_once_per_entry(self):
        script = r'''
set -e
CLIENT=ogui-steam
id() { echo zany130; }
systemctl() { echo "queued: $*"; }
post_gamescope_start() { echo upstream; }
. "$1"
. "$1"
post_gamescope_start
post_gamescope_start
'''
        run = subprocess.run(
            ["bash", "-c", script, "test", str(HOOK)],
            check=True, text=True, capture_output=True,
        )
        self.assertEqual(run.stdout.splitlines(), [
            "queued: --user --no-block start lg-buddy-gamemode@ogui-steam.service",
            "upstream",
        ] * 2)

    def test_other_account_does_not_queue_wake(self):
        script = r'''
set -e
CLIENT=steam
id() { echo otheruser; }
systemctl() { echo unexpected; exit 1; }
post_gamescope_start() { echo upstream; }
. "$1"
post_gamescope_start
'''
        run = subprocess.run(
            ["bash", "-c", script, "test", str(HOOK)],
            check=True, text=True, capture_output=True,
        )
        self.assertEqual(run.stdout.splitlines(), ["upstream"])

    def test_no_boot_wake_or_global_network_wait(self):
        unit = (SYSTEM / "etc/systemd/system/LG_Buddy.service").read_text()
        self.assertIn("ExecStart=/usr/bin/true", unit)
        self.assertIn("ExecStop=/usr/libexec/LG_Buddy_Shutdown", unit)
        self.assertNotIn("network-online.target", unit)
        self.assertFalse((SYSTEM / "etc/systemd/system/LG_Buddy.timer").exists())
        wake = (SYSTEM / "usr/lib/systemd/user/lg-buddy-gamemode@.service").read_text()
        self.assertIn("PartOf=gamescope-session-plus@%i.service", wake)
        self.assertIn("Requisite=gamescope-session-plus@%i.service", wake)
        self.assertNotIn("network-online.target", wake)


if __name__ == "__main__":
    unittest.main()
