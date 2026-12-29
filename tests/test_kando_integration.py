"""Exercise the actual image stage with package operations stubbed and temp install roots."""
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class KandoIntegrationTests(unittest.TestCase):
    def test_image_install_and_bad_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'fixture.tar.gz'
            with tarfile.open(archive, 'w:gz') as tar:
                for name, content in [('kando-kwin-manager', b'#!/usr/bin/python3\nprint("fixture")\n'),
                                      ('LICENSE', b'MIT fixture\n')]:
                    info = tarfile.TarInfo(name)
                    info.size = len(content)
                    tar.addfile(info, io.BytesIO(content))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            script = r'''
set -euo pipefail
source "$REPO/build_files/lib/common.sh"
dnf_install_with_retry() { :; }
dnf5() { :; }
rpmfusion_repo_args=()
download_verified() { cp "$FIXTURE" "$2"; verify_sha256 "$2" "$3"; }
install() {
    local args=("$@")
    local dest="${args[-1]}"
    case "$dest" in /usr/bin/kando-kwin-manager|/usr/share/licenses/kando-kwin-manager/LICENSE) ;;
        *) echo "unexpected install: $dest" >&2; exit 99;; esac
    args[-1]="$TEST_ROOT$dest"
    command install "${args[@]}"
}
# Run only the Kando section, without touching Gaze or the host's PAM files.
source <(sed -n '/^# Install only the independent manager/,$p' "$REPO/build_files/stages/04-third-party-packages.sh")
'''
            env = dict(os.environ, REPO=str(ROOT), FIXTURE=str(archive), TEST_ROOT=str(root / 'good'),
                       TMPDIR=str(root), KANDO_MANAGER_VERSION='v0.2.0', KANDO_MANAGER_SHA256=digest)
            result = subprocess.run(['bash', '-c', script], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            installed = root / 'good/usr/bin/kando-kwin-manager'
            self.assertTrue(os.access(installed, os.X_OK))
            self.assertEqual(subprocess.check_output([str(installed)], text=True).strip(), 'fixture')
            self.assertTrue((root / 'good/usr/share/licenses/kando-kwin-manager/LICENSE').is_file())
            env.update(TEST_ROOT=str(root / 'bad'), KANDO_MANAGER_SHA256='0' * 64)
            failed = subprocess.run(['bash', '-c', script], env=env, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((root / 'bad/usr/bin/kando-kwin-manager').exists())

    def test_recipes_are_thin_unprivileged_wrappers(self):
        recipes = (ROOT / 'system_files/usr/share/ublue-os/just/95-bazzite-dx.just').read_text()
        for recipe, command in [('setup-kando', 'setup'), ('update-kando-integration', 'update'),
                                ('kando-status', 'status'), ('remove-kando-integration', 'remove')]:
            self.assertRegex(recipes, rf'(?m)^{recipe}:\n    /usr/bin/kando-kwin-manager {command}\n')
            dry = subprocess.run(['just', '--justfile', str(ROOT / 'system_files/usr/share/ublue-os/just/95-bazzite-dx.just'),
                                  '--dry-run', recipe], capture_output=True, text=True) if __import__('shutil').which('just') else None
            if dry:
                self.assertEqual(dry.returncode, 0, dry.stderr)
                self.assertIn(f'/usr/bin/kando-kwin-manager {command}', dry.stderr + dry.stdout)

    def test_pin_and_digest_are_adjacent_and_renovate_managed(self):
        build = (ROOT / 'build_files/build.sh').read_text()
        self.assertRegex(build, r'depName=zany130/kando-kwin-manager\nKANDO_MANAGER_VERSION="v\d+\.\d+\.\d+"\nKANDO_MANAGER_SHA256="[a-f0-9]{64}"')
        config = (ROOT / '.github/renovate.json5').read_text()
        self.assertIn("depNameTemplate: 'zany130/kando-kwin-manager'", config)
        self.assertIn('KANDO_MANAGER_SHA256="(?<currentDigest>', config)
        self.assertIn("matchPackageNames: ['zany130/kando-kwin-manager'],\n      pinDigests: true,\n      automerge: false", config)

    def test_no_native_build_or_auto_enable_in_image(self):
        stage = (ROOT / 'build_files/stages/04-third-party-packages.sh').read_text().split('# Install only the independent manager.', 1)[1]
        for forbidden in ('cmake ', 'ninja ', 'kwin-devel', 'gcc-c++', 'podman ', 'systemctl ', ' setup', '.so'):
            self.assertNotIn(forbidden, stage)
        self.assertNotIn('kando', (ROOT / 'Containerfile').read_text().lower())
        self.assertIn('download_verified', stage)
        self.assertIn('--no-same-owner --no-same-permissions', stage)


if __name__ == '__main__':
    unittest.main()
