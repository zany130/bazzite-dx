import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "system_files"
HELPER = SYSTEM / "usr/libexec/lg-buddy-sleep"


class TestLGBuddySleep(unittest.TestCase):
    def run_phase(self, phase, modes=(), fail_stop=False, fail_power=False, fail_restart=False):
        with tempfile.TemporaryDirectory() as runtime:
            for mode in modes:
                (pathlib.Path(runtime) / f"lg-buddy-gamemode-{mode}").mkdir()
            script = r'''
source "$1"
runtime_dir_for_owner() { printf '%s\n' "$TEST_RUNTIME"; }
# Override the runner, not the sleep logic. No real TV or systemd calls.
as_owner() {
    shift
    printf '%s\n' "$*"
    case "$*" in
        "systemctl --user stop "*) [[ "$FAIL_STOP" != 1 ]] ;;
        *" power off") [[ "$FAIL_POWER" != 1 ]] ;;
        "systemctl --user --no-block restart "*) [[ "$FAIL_RESTART" != 1 ]] ;;
    esac
}
main "$2"
'''
            return subprocess.run(
                ["bash", "-c", script, "test", str(HELPER), phase],
                text=True, capture_output=True,
                env={**os.environ, "TEST_RUNTIME": runtime,
                     "FAIL_STOP": str(int(fail_stop)),
                     "FAIL_POWER": str(int(fail_power)),
                     "FAIL_RESTART": str(int(fail_restart))},
            )

    def test_desktop_does_nothing_on_sleep_or_resume(self):
        for phase in ("pre", "post"):
            with self.subTest(phase=phase):
                result = self.run_phase(phase)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")

    def test_game_mode_stops_wake_before_power_off(self):
        result = self.run_phase("pre", ("ogui-steam",))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), [
            "systemctl --user stop lg-buddy-gamemode@ogui-steam.service",
            "/home/zany130/.local/bin/alga power off",
        ])

    def test_both_game_modes_queue_resume_without_waiting(self):
        for mode in ("ogui-steam", "steam"):
            with self.subTest(mode=mode):
                result = self.run_phase("post", (mode,))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout.splitlines(), [
                    f"systemctl --user --no-block restart lg-buddy-gamemode@{mode}.service",
                ])

    def test_failed_stop_does_not_race_tv_power_off(self):
        result = self.run_phase("pre", ("steam",), fail_stop=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines(), [
            "systemctl --user stop lg-buddy-gamemode@steam.service",
        ])
        self.assertIn("could not stop", result.stderr)

    def test_tv_failure_does_not_block_suspend(self):
        result = self.run_phase("pre", ("steam",), fail_power=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("power-off failed", result.stderr)

    def test_user_bus_failure_does_not_fail_resume(self):
        result = self.run_phase("post", ("steam",), fail_restart=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("could not queue", result.stderr)

    def test_actual_runner_has_finite_timeout_and_drops_privileges(self):
        script = r'''
source "$1"
timeout() { printf '%s\n' "$*"; }
as_owner /run/user/1000 systemctl --user --no-block restart example.service
'''
        result = subprocess.run(
            ["bash", "-c", script, "test", str(HELPER)],
            check=True, text=True, capture_output=True,
        )
        self.assertIn("--kill-after=1s 3s runuser -u zany130 -- env", result.stdout)
        self.assertIn("DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus", result.stdout)

    def test_sleep_units_use_pre_and_stop_post_not_frozen_hooks(self):
        self.assertFalse((SYSTEM / "usr/lib/systemd/system-sleep/lg-buddy-sleep").exists())
        for mode in ("suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate"):
            drop = SYSTEM / f"usr/lib/systemd/system/systemd-{mode}.service.d/90-lg-buddy.conf"
            contents = drop.read_text()
            self.assertIn("ExecStartPre=-/usr/libexec/lg-buddy-sleep pre", contents)
            self.assertIn("ExecStopPost=-/usr/libexec/lg-buddy-sleep post", contents)


if __name__ == "__main__":
    unittest.main()
