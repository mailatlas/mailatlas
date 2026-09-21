# Releasing MailAtlas

MailAtlas publishes a Python wheel and source distribution from a version tag, creates a GitHub
Release, and then updates the dedicated Homebrew tap. The release workflow validates and tests the
tagged source before it publishes anything.

## One-time setup

### PyPI

Configure a GitHub Actions Trusted Publisher for the `mailatlas` PyPI project with these values:

- owner: `mailatlas`
- repository: `mailatlas`
- workflow: `.github/workflows/release.yml`
- environment: `pypi`

Create the matching `pypi` environment in the GitHub repository. The workflow uses OIDC through
`pypa/gh-action-pypi-publish`, so it does not need a long-lived PyPI API token.

### Homebrew

1. Confirm the tap repository exists at `mailatlas/homebrew-mailatlas` and contains `Formula/`.
2. Set the `HOMEBREW_TAP_REPOSITORY` repository variable to `mailatlas/homebrew-mailatlas`.
3. Set `HOMEBREW_TAP_TOKEN` to a fine-grained token with `Contents: Read and write` permission on
   the tap repository.

If either Homebrew setting is absent, the Python package and GitHub Release still publish, but the
tap update is skipped.

## Prepare a release candidate

1. Choose the version and update `project.version` in [`pyproject.toml`](../../pyproject.toml).
2. Move the shipped entries from `Unreleased` into the matching version section in
   [`CHANGELOG.md`](../../CHANGELOG.md). Call out breaking alpha changes explicitly.
3. Confirm the README, public docs, examples, support policy, and security policy describe the same
   shipped commands and behavior.
4. From a Python 3.12 development environment, run:

   ```bash
   make check PYTHON=.build-venv/bin/python
   make smoke-release PYTHON=.build-venv/bin/python
   .build-venv/bin/python scripts/verify_release.py --tag vX.Y.Z
   ```

   `make smoke-release` deletes generated `dist/`, `build/`, and `src/mailatlas.egg-info/` content,
   builds a clean wheel and source distribution, checks the source distribution's tests and
   synthetic fixtures, runs those packaged tests, and installs both artifacts in isolated virtual
   environments.

5. Confirm `dist/` contains exactly these files:

   ```text
   mailatlas-X.Y.Z-py3-none-any.whl
   mailatlas-X.Y.Z.tar.gz
   ```

6. Commit the release candidate and wait for CI on `main` to pass.

Do not put the generated Homebrew formula or any other file in `dist/`. PyPI accepts only Python
distribution artifacts from that directory.

## Publish

Create the version tag only after the release candidate is on `main` and CI is green:

```bash
git tag -a vX.Y.Z -m "MailAtlas X.Y.Z"
git push origin vX.Y.Z
```

The release workflow then performs these steps in order:

1. Verify that the tag is exactly `v` plus `project.version`.
2. Run the full test suite.
3. Clean, build, and smoke-test exactly one wheel and one source distribution.
4. Render and syntax-check `release-assets/mailatlas.rb` from the built source distribution. Its URL
   points to the matching source-distribution asset on the GitHub Release, and its checksum is
   calculated from that same file.
5. Publish the wheel and source distribution to PyPI through Trusted Publishing.
6. Create the GitHub Release with the wheel, source distribution, and formula.
7. Copy the formula to the Homebrew tap when its variable and token are configured.

Formula rendering deliberately writes to `release-assets/`, never `dist/`. Keep that separation
intact so formula validation can gate publication without contaminating the files sent to PyPI.

## Verify the published release

Watch the release workflow and inspect the release assets:

```bash
gh run list --workflow release.yml --limit 3
gh run view <run-id>
gh release view vX.Y.Z
```

The GitHub Release must contain the wheel, `mailatlas-X.Y.Z.tar.gz`, and `mailatlas.rb`. Then verify
each public install path from a clean environment:

```bash
python3.12 -m venv /tmp/mailatlas-release-check
/tmp/mailatlas-release-check/bin/python -m pip install "mailatlas==X.Y.Z"
/tmp/mailatlas-release-check/bin/mailatlas doctor

uv tool install "mailatlas==X.Y.Z"
mailatlas doctor

brew update
brew tap mailatlas/mailatlas
brew install mailatlas/mailatlas/mailatlas
mailatlas doctor
```

Finally, confirm the tap formula URL ends in
`/releases/download/vX.Y.Z/mailatlas-X.Y.Z.tar.gz` and its SHA-256 matches that GitHub Release
asset.

## Failure handling

- If validation or tests fail before PyPI publication, fix the release candidate and create a new
  tag only after the corrected commit is ready. Do not reuse a published version.
- If PyPI succeeds but a later GitHub Release or Homebrew step fails, preserve the published tag and
  artifacts. Repair only the failed downstream step; PyPI versions are immutable.
- Package publication and the `mailatlas.dev` deployment are separate. Verify both before making a
  launch announcement.
