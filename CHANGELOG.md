# Changelog

All notable changes to MailAtlas are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versioning stays
semantic, but the project is still in alpha and may ship breaking changes between minor releases.

## [Unreleased]

## [0.3.0]

### Added

- Added provider-backed outbound email through SMTP, the Gmail API, and Cloudflare Email Service,
  with local drafts, dry runs, sent-message records, attachments, BCC handling, provider status,
  and idempotency keys in the same email workspace.
- Added Gmail OAuth authorization, status, and logout commands, including send-only, receive-only,
  and combined capabilities plus optional operating-system keychain storage.
- Added provider-neutral mailbox receive for Gmail and IMAP, with incremental cursors, bounded
  receive passes, foreground polling, account status, and receive-run history.
- Added an optional stdio MCP server for listing, reading, and exporting stored messages; inspecting
  sent messages; creating drafts; and explicitly enabling live receive or send actions.
- Added `limit` and `offset` pagination to MCP document and sent-message list tools.

### Changed

- Replaced the IMAP-specific `sync` workflow with `receive --provider imap` and the shared
  `ReceiveConfig` API used by Gmail and IMAP.
- Moved the docs site, examples, sample data, Homebrew tap, and private planning into dedicated
  MailAtlas organization repositories while keeping the Python package, CLI, tests, release
  workflow, and public governance files in this repository.
- Release verification now rejects tag/package-version mismatches and stale or unexpected build
  artifacts, installs both the wheel and source distribution, and verifies that the source
  distribution contains its tests and synthetic fixtures.
- Updated the package and CLI descriptions to reflect Gmail, IMAP, MCP, and provider-backed send.

### Fixed

- Fixed generated Homebrew formulas to download the exact GitHub Release source distribution whose
  SHA-256 checksum is embedded in the formula.

### Security

- Hardened HTML and PDF export to sanitize stored HTML. Scripts and active content, remote
  auto-loading subresources, raw data URLs, SVG, and unregistered local resources are removed;
  ordinary HTTP(S) and `mailto:` links remain usable; and only allowlisted extracted raster images
  are embedded. PDF rendering also denies outbound HTTP(S), uses an isolated browser profile, and
  no longer passes `--no-sandbox` or broad file-access flags.

### Removed

- Removed the `sync` CLI command and the IMAP-specific `ImapSyncConfig` and `sync_imap` API. Use
  `receive --provider imap` or `ReceiveConfig(provider="imap")` instead.
- Removed the docs site, example app and demo scripts, rich sample-data corpus, Homebrew formula
  source, private specs, and obsolete setup files from the core package repository.

## [0.2.0]

### Added

- Markdown export bundles for AI-oriented review workflows.
- `mailatlas doctor` and a simpler local developer command surface via `make`.
- Release hardening for artifact staging and Homebrew formula rendering.
- `SUPPORT.md`, issue-template routing, and Dependabot configuration for public repo maintenance.
- `RELEASING.md` with PyPI Trusted Publishing and Homebrew tap setup instructions.

### Changed

- Simplified the public CLI to the core commands: `ingest`, `list`, `get`, and `sync`.
- Unified local storage around the `.mailatlas` root model with `MAILATLAS_HOME` and `--root`.
- Refreshed the README, installation docs, quickstart, IMAP guide, examples, and landing page to
  match the current alpha product.
- Tightened CI with coverage enforcement and end-to-end checks for documented CLI
  behavior.
- Simplified the local developer workflow.
- README, contribution docs, installation docs, and packaging notes now describe the current alpha
  release posture without pre-launch wording.
- Package metadata now links directly to the changelog, support policy, code of conduct, and
  security policy.
- The tag-based release workflow now publishes to PyPI and can update a dedicated Homebrew tap
  when the required GitHub variable and secret are configured.

### Removed

- The experimental `brief` feature and its AI-provider surface from the public product.
- The broken GitHub Pages deploy workflow from the repository.

## [0.1.0]

### Added

- Initial alpha release of the MailAtlas CLI, Python API, docs site, synthetic fixtures, and
  release packaging helpers.
