from __future__ import annotations

import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import ModuleType


ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseToolingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.formula = _load_module(
            "mailatlas_render_homebrew_formula",
            ROOT / ".github" / "scripts" / "render_homebrew_formula.py",
        )
        cls.smoke = _load_module("mailatlas_smoke_release", ROOT / "scripts" / "smoke_release.py")
        cls.verify = _load_module("mailatlas_verify_release", ROOT / "scripts" / "verify_release.py")

    def test_formula_downloads_the_exact_hashed_release_sdist(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sdist = Path(temp_dir) / "mailatlas-0.3.0.tar.gz"
            payload = b"mailatlas source distribution"
            sdist.write_bytes(payload)

            rendered = self.formula.render_formula(
                owner="mailatlas",
                version="0.3.0",
                sdist_path=sdist,
            )

        self.assertIn(
            'url "https://github.com/mailatlas/mailatlas/releases/download/v0.3.0/mailatlas-0.3.0.tar.gz"',
            rendered,
        )
        self.assertIn(f'sha256 "{hashlib.sha256(payload).hexdigest()}"', rendered)
        self.assertNotIn("archive/refs/tags", rendered)

    def test_formula_rejects_a_different_sdist_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sdist = Path(temp_dir) / "mailatlas-0.2.0.tar.gz"
            sdist.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "mailatlas-0.3.0.tar.gz"):
                self.formula.render_formula(owner="mailatlas", version="0.3.0", sdist_path=sdist)

    def test_release_tag_must_match_package_version(self) -> None:
        self.verify.verify_tag("v0.3.0", "0.3.0")
        for tag in ("0.3.0", "v0.2.0", "v0.3.0-rc1"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                self.verify.verify_tag(tag, "0.3.0")

    def test_smoke_release_rejects_stale_or_extra_dist_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            dist = Path(temp_dir)
            wheel = dist / "mailatlas-0.3.0-py3-none-any.whl"
            sdist = dist / "mailatlas-0.3.0.tar.gz"
            wheel.touch()
            sdist.touch()
            self.assertEqual(self.smoke._artifact_paths(dist, "0.3.0"), (wheel, sdist))

            (dist / "mailatlas-0.2.0.tar.gz").touch()
            with self.assertRaisesRegex(ValueError, "unexpected: mailatlas-0.2.0.tar.gz"):
                self.smoke._artifact_paths(dist, "0.3.0")

    def test_sdist_manifest_keeps_tests_and_fixtures_together(self) -> None:
        manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
        self.assertIn("recursive-include tests *.py", manifest)
        self.assertIn("recursive-include tests/fixtures *", manifest)
        self.assertIn("include scripts/smoke_release.py", manifest)
        self.assertIn("include .github/scripts/render_homebrew_formula.py", manifest)

    def test_release_workflow_verifies_before_publish_and_stages_formula_elsewhere(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        verify_index = workflow.index("- name: Validate release tag")
        test_index = workflow.index("- name: Run test suite")
        smoke_index = workflow.index("- name: Build and smoke-test release artifacts")
        publish_index = workflow.index("- name: Publish to PyPI")
        formula_index = workflow.index("- name: Render Homebrew formula")
        formula_validation_index = workflow.index("- name: Validate Homebrew formula syntax")
        self.assertLess(verify_index, test_index)
        self.assertLess(test_index, smoke_index)
        self.assertLess(smoke_index, formula_index)
        self.assertLess(formula_index, formula_validation_index)
        self.assertLess(formula_validation_index, publish_index)
        self.assertIn("--output release-assets/mailatlas.rb", workflow)
        self.assertIn("ruby -c release-assets/mailatlas.rb", workflow)
        self.assertNotIn("--output dist/mailatlas.rb", workflow)


if __name__ == "__main__":
    unittest.main()
