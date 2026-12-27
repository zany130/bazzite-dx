"""Validate the GRUB one-time boot helper and recipe registration."""
import pathlib
import subprocess
import unittest
import os

ROOT = pathlib.Path(__file__).resolve().parents[1]
HELPER = ROOT / "system_files/usr/bin/boot-grub"
RECIPE = ROOT / "system_files/usr/share/ublue-os/just/86-bazzite-grub.just"
STAGE = ROOT / "build_files/stages/08-services.sh"
SUDOERS = ROOT / "system_files/usr/share/ublue-os/boot-grub.sudoers"


class TestBootGrub(unittest.TestCase):
    def test_boot_selection_and_failure_paths(self):
        run = subprocess.run(
            ["bash", str(ROOT / "tests/test_boot_grub.sh")],
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(run.stdout.count("PASS "), 14)

    def test_helper_is_executable_and_both_recipes_are_registered(self):
        self.assertTrue(os.access(HELPER, os.X_OK))
        text = RECIPE.read_text()
        self.assertIn("boot-grub:\n    /usr/bin/boot-grub", text)
        self.assertIn("setup-boot-grub-steam:", text)
        self.assertIn('steam://addnonsteamgame/%2Fusr%2Fbin%2Fboot-grub', text)
        stage = STAGE.read_text()
        self.assertIn('import "/usr/share/ublue-os/just/86-bazzite-grub.just"', stage)
        self.assertIn('grep -Fxq "$grub_just_import" /usr/share/ublue-os/justfile', stage)

    def test_steam_setup_does_not_grant_unrestricted_efi_access(self):
        text = RECIPE.read_text()
        self.assertEqual(
            SUDOERS.read_text().strip(),
            '%wheel ALL=(root) NOSETENV: NOPASSWD: /usr/bin/boot-grub ""',
        )
        self.assertIn("sudo visudo -cf /usr/share/ublue-os/boot-grub.sudoers", text)
        self.assertIn("sudo install -m 0440 /usr/share/ublue-os/boot-grub.sudoers /etc/sudoers.d/boot-grub", text)
        self.assertNotIn("NOPASSWD: /usr/sbin/efibootmgr", text)


if __name__ == "__main__":
    unittest.main()
