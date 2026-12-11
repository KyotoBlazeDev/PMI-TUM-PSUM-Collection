# Contributing to the PMI, TUM, and PSUM collection

## Reusing code

- Start with the folder for the project and edition you want to reuse. Read its README, license files, source notices, and any third-party notices.
- The root [LICENSE](LICENSE) contains LGPL 2.1. Some editions carry their own notices, including MIT notices in TUM and PSUM Check – Business Edition and a BSD 3-Clause notice in PMI. Keep the copyright, license, and attribution notices required by the material you copy or redistribute.
- Check the terms for third-party artwork, fonts, icons, and other assets separately. If the applicable terms are unclear, ask in a GitHub issue before redistributing the material.

## Reporting issues and proposing changes

1. Open an issue and name the project and edition. For a bug, include the Windows and runtime versions, steps to reproduce, and what you expected to happen. Remove personal data and device identifiers from examples.
2. Fork the repository, create a branch from `main`, and keep each pull request focused on one change. Use the edition's README to install dependencies and run relevant tests or build checks.
3. In the pull request, describe what changed, why, and how you tested it. Keep dependency manifests and lockfiles with source changes. Leave installed dependencies, build output, logs, and local databases out of the commit.
4. Preserve historical documents and attribution. For development history corrections, add a dated source to [DEVELOPMENT_TIMELINE.md](DEVELOPMENT_TIMELINE.md). Include the source and reuse terms for any third-party material you add.
