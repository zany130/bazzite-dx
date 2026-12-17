"""Pull-request build steps stay validating without publish work."""

import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "build.yml"
PUBLISH_IF = (
    "github.event_name != 'pull_request' "
    "&& inputs.verified_head == '' "
    "&& github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
)
PR_SKIPPED = {
    "Rechunk with Chunkah",
    "Generate Build Tags",
    "Tag Image",
}
ALWAYS_ON_PR = {
    "Checkout",
    "Check Just Syntax",
    "Build Image",
}
PUBLISH_STEPS = {
    "Login to GitHub Container Registry",
    "Push To GHCR",
    "Install Cosign",
    "Sign container image",
}


def parse_steps(text):
    steps = []
    current = None
    for line in text.splitlines():
        if line.startswith("      - name: "):
            if current:
                steps.append(current)
            current = {"name": line.split(": ", 1)[1], "if": None, "body": []}
            continue
        if current is None:
            continue
        if line.startswith("        if: "):
            current["if"] = line.split(": ", 1)[1]
        current["body"].append(line)
    if current:
        steps.append(current)
    return steps


class PullRequestBuildWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = WORKFLOW.read_text()
        cls.steps = parse_steps(cls.text)
        cls.by_name = {step["name"]: step for step in cls.steps}

    def test_required_check_name_is_unchanged(self):
        self.assertIn("name: Build and push image\n", self.text)
        self.assertIn("build_push:\n", self.text)
        self.assertEqual(len(self.by_name), len(self.steps))

    def test_pull_requests_still_build_and_keep_existing_checks(self):
        for name in ALWAYS_ON_PR:
            self.assertIsNone(self.by_name[name]["if"], name)

    def test_pull_requests_skip_rechunk_and_registry_tags(self):
        for name in PR_SKIPPED:
            self.assertEqual(
                self.by_name[name]["if"],
                "github.event_name != 'pull_request'",
                name,
            )

    def test_publishing_rechunks_the_built_image_with_chunkah(self):
        body = "\n".join(self.by_name["Rechunk with Chunkah"]["body"])
        self.assertIn('just rechunk \\\n            "${IMAGE_NAME}" \\\n            "${DEFAULT_TAG}"', body)
        self.assertNotIn("just ostree-rechunk", body)

    def test_rechunk_failure_fails_the_workflow_step(self):
        body = self.by_name["Rechunk with Chunkah"]["body"]
        script = textwrap.dedent("\n".join(body[body.index("        run: |") + 1:]))
        with tempfile.TemporaryDirectory() as tmp:
            just = Path(tmp) / "just"
            just.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$ARGS_FILE"\nexit 1\n')
            just.chmod(0o755)
            env = os.environ.copy()
            env.update(
                PATH=f"{tmp}{os.pathsep}{env['PATH']}",
                IMAGE_NAME="test-image",
                DEFAULT_TAG="stable",
                ARGS_FILE=f"{tmp}/args",
            )
            result = subprocess.run(
                ["bash", "-eo", "pipefail", "-c", script],
                env=env, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                Path(env["ARGS_FILE"]).read_text().splitlines(),
                ["rechunk", "test-image", "stable"],
            )

    def test_default_rechunk_recipe_uses_chunkah_and_fails_on_unhandled_rpm6_candidates(self):
        justfile = (WORKFLOW.parents[2] / "Justfile").read_text()
        recipe = justfile.split("\nrechunk $target_image=", 1)[1].split(
            "\n# ", 1
        )[0]
        self.assertIn("quay.io/coreos/chunkah:latest", recipe)
        self.assertIn("awk -F '\\t' '$3 == \"6\" && $4 == \"(none)\"'", recipe)
        self.assertIn("ERROR: RPM v6 packages without SIZE metadata remain", recipe)
        self.assertIn('exit 1', recipe)
        self.assertIn(
            '--mount=type=image,src="${target_image}:${tag}",target=/chunkah',
            recipe,
        )
        self.assertNotIn("target=/chunkah,ro", recipe)
        self.assertNotIn("compose build-chunked-oci", recipe)

    def test_main_still_publishes_and_signs(self):
        for name in PUBLISH_STEPS:
            self.assertEqual(self.by_name[name]["if"], PUBLISH_IF, name)

    def test_toolchain_cleanup_runs_only_on_small_disks(self):
        disk = self.by_name["Check free disk space"]
        cleanup = self.by_name["Maximize build space"]
        self.assertIsNone(disk["if"])
        self.assertEqual(cleanup["if"], "steps.disk.outputs.squeeze == 'true'")
        body = "\n".join(disk["body"])
        self.assertIn("threshold_kib=$((70 * 1024 * 1024))", body)
        self.assertIn('echo "squeeze=true"', body)
        self.assertIn('echo "squeeze=false"', body)
        cleanup_body = "\n".join(cleanup["body"])
        self.assertIn(
            "ublue-os/remove-unwanted-software@695eb75bc387dbcd9685a8e72d23439d8686cba6",
            cleanup_body,
        )

    def test_skipped_pull_request_steps_have_no_later_dependency(self):
        for step in self.steps:
            body = "\n".join(step["body"])
            uses_skipped_output = (
                "steps.gen-build-tags.outputs" in body or "steps.rechunk.outputs" in body
            )
            if not uses_skipped_output:
                continue
            self.assertIsNotNone(step["if"], step["name"])
            self.assertIn("github.event_name != 'pull_request'", step["if"], step["name"])


if __name__ == "__main__":
    unittest.main()
