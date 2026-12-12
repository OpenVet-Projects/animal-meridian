# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Animal Meridian is the new name of VetClaw. The project is published by OpenVet.
- Check a reference list with VetEvidence from Python or a function-calling agent. Individual citations retain their source links and verification status.
- The checker clears old results when either input changes. Its 96 lookups use the same source as the display table. Emergency referrals remain visible.

### Added

- Community and governance files: Code of Conduct, security policy, citation
  metadata, issue templates, and a pull request template.
- Schema validation for skills to enforce the SKILL-TEMPLATE format.
- Continuous integration to validate skills and the SDK on each change.
- A machine-readable skill index for programmatic discovery of the library.
- Hermes function-calling integration (`integrations/hermes/`): skill-discovery
  tools plus openFDA tools so a Hermes (or any function-calling) agent can use
  VetClaw, including when it runs in front of OpenClaw.
- `docs/clinical-review-2026.md` records 14 topics and identifies which require veterinary review.

### Changed

- Fluid calculations, NSAID regimens, withdrawal estimates and blanket safety claims are withheld pending veterinary review. Replace older copies of affected skills and the checker.
- Reliability improvements to the openFDA SDK (query handling, tests, packaging).

## [0.1.0] - 2026-03

### Added

- Initial public release of VetClaw: 51 veterinary AI skills for OpenClaw and
  compatible agent frameworks, organized into six categories — clinical, pharma,
  species, literature, safety, and databases.
- Species-first design: skills account for species differences and require or
  account for species identification before returning clinical information.
- Reference SDK clients (Python and TypeScript) for the openFDA Animal &
  Veterinary adverse-event API.
- Repository documentation: README, CONTRIBUTING guide, SKILL-TEMPLATE, and the
  MIT license.

[Unreleased]: https://github.com/openvet-projects/vetclaw/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/openvet-projects/vetclaw/releases/tag/v0.1.0
