from __future__ import annotations

import argparse
import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"


def project_version(pyproject_path: Path = PYPROJECT) -> str:
    with pyproject_path.open("rb") as handle:
        data = tomllib.load(handle)
    try:
        version = data["project"]["version"]
    except KeyError as error:
        raise ValueError(f"Missing project.version in {pyproject_path}") from error
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"project.version in {pyproject_path} must be a non-empty string")
    return version


def verify_tag(tag: str, version: str) -> None:
    expected_tag = f"v{version}"
    if tag != expected_tag:
        raise ValueError(f"Release tag {tag!r} does not match package version {version!r}; expected {expected_tag!r}.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify that a MailAtlas release tag matches pyproject.toml.")
    parser.add_argument("--tag", required=True, help="Release tag, including the leading v (for example, v0.3.0).")
    parser.add_argument("--pyproject", type=Path, default=PYPROJECT, help="Path to pyproject.toml.")
    args = parser.parse_args()

    version = project_version(args.pyproject.expanduser().resolve())
    try:
        verify_tag(args.tag, version)
    except ValueError as error:
        parser.error(str(error))
    print(f"Release tag {args.tag} matches package version {version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
