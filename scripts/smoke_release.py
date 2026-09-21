from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
EGG_INFO = ROOT / "src" / "mailatlas.egg-info"
FIXTURE_NAME = "atlas-market-map.eml"


def _run(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=cwd or ROOT, check=True)


def _project_version(pyproject_path: Path = ROOT / "pyproject.toml") -> str:
    with pyproject_path.open("rb") as handle:
        return str(tomllib.load(handle)["project"]["version"])


def _clean_generated_artifacts() -> None:
    for path in (DIST, BUILD, EGG_INFO):
        shutil.rmtree(path, ignore_errors=True)


def _artifact_paths(dist_path: Path, version: str) -> tuple[Path, Path]:
    wheel = dist_path / f"mailatlas-{version}-py3-none-any.whl"
    sdist = dist_path / f"mailatlas-{version}.tar.gz"
    expected = {wheel.name, sdist.name}
    actual = {entry.name for entry in dist_path.iterdir()} if dist_path.is_dir() else set()
    if actual != expected:
        missing = sorted(expected - actual)
        unexpected = sorted(actual - expected)
        details: list[str] = []
        if missing:
            details.append(f"missing: {', '.join(missing)}")
        if unexpected:
            details.append(f"unexpected: {', '.join(unexpected)}")
        raise ValueError(
            "dist/ must contain exactly the wheel and source distribution for "
            f"MailAtlas {version} ({'; '.join(details) or 'artifact mismatch'})."
        )
    return wheel, sdist


def _validate_sdist_contents(sdist: Path, version: str) -> None:
    prefix = Path(f"mailatlas-{version}")
    required = {
        (prefix / "scripts" / "smoke_release.py").as_posix(),
        (prefix / "scripts" / "verify_release.py").as_posix(),
        (prefix / "tests" / "test_mailatlas.py").as_posix(),
        (prefix / "tests" / "test_release_tooling.py").as_posix(),
    }
    required.update(
        (prefix / path.relative_to(ROOT)).as_posix()
        for path in (ROOT / "tests" / "fixtures").iterdir()
        if path.is_file()
    )
    with tarfile.open(sdist, mode="r:gz") as archive:
        members = {member.name for member in archive.getmembers() if member.isfile()}
    missing = sorted(required - members)
    if missing:
        raise ValueError(f"Source distribution is missing test or fixture files: {', '.join(missing)}")


def _run_sdist_tests(sdist: Path, version: str, temp_root: Path) -> None:
    extract_root = temp_root / "sdist-source"
    venv_path = temp_root / "sdist-tests-venv"
    python_bin = venv_path / "bin" / "python"
    pip_bin = venv_path / "bin" / "pip"
    extract_root.mkdir()
    with tarfile.open(sdist, mode="r:gz") as archive:
        extract_root_resolved = extract_root.resolve()
        for member in archive.getmembers():
            member_path = (extract_root / member.name).resolve()
            if member_path != extract_root_resolved and extract_root_resolved not in member_path.parents:
                raise ValueError(f"Unsafe path in source distribution: {member.name}")
            if member.issym() or member.islnk():
                raise ValueError(f"Source distribution must not contain links: {member.name}")
        try:
            archive.extractall(extract_root, filter="data")
        except TypeError:
            archive.extractall(extract_root)
    source_root = extract_root / f"mailatlas-{version}"

    _run(sys.executable, "-m", "venv", venv_path.as_posix())
    _run(pip_bin.as_posix(), "install", "--no-deps", sdist.as_posix())
    _run(
        python_bin.as_posix(),
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-v",
        cwd=source_root,
    )


def _smoke_install(artifact: Path, fixture: Path, temp_root: Path, label: str) -> None:
    install_root = temp_root / label
    venv_path = install_root / "venv"
    workspace_path = install_root / ".mailatlas"
    python_bin = venv_path / "bin" / "python"
    pip_bin = venv_path / "bin" / "pip"
    cli_bin = venv_path / "bin" / "mailatlas"
    install_root.mkdir()

    _run(sys.executable, "-m", "venv", venv_path.as_posix())
    _run(pip_bin.as_posix(), "install", "--no-deps", artifact.as_posix())
    _run(python_bin.as_posix(), "-c", "import mailatlas")
    _run(cli_bin.as_posix(), "--help")
    _run(cli_bin.as_posix(), "ingest", fixture.as_posix(), "--root", workspace_path.as_posix())


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and smoke-test MailAtlas release artifacts.")
    parser.add_argument("--build", action="store_true", help="Remove generated artifacts and build a clean wheel and sdist first.")
    parser.add_argument("--expected-version", help="Fail unless this version matches pyproject.toml.")
    args = parser.parse_args()

    version = _project_version()
    if args.expected_version and args.expected_version != version:
        raise SystemExit(
            f"Expected release version {args.expected_version!r}, but pyproject.toml declares {version!r}."
        )

    if args.build:
        _clean_generated_artifacts()
        _run(sys.executable, "-m", "build")

    try:
        wheel, sdist = _artifact_paths(DIST, version)
        _validate_sdist_contents(sdist, version)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    fixture = ROOT / "tests" / "fixtures" / FIXTURE_NAME
    if not fixture.is_file():
        raise SystemExit(f"Release smoke fixture not found: {fixture}")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_root = Path(temp_dir)
        _run_sdist_tests(sdist, version, temp_root)
        _smoke_install(wheel, fixture, temp_root, "wheel")
        _smoke_install(sdist, fixture, temp_root, "sdist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
