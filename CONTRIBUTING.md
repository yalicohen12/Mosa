# Contributing to Mosa

## Licensing of contributions
- Code under `app/engine/` is Apache-2.0 (see `app/engine/LICENSE`); everything else is AGPL-3.0-or-later (see `LICENSE`).
- Contributions are accepted under the licence of the directory they land in (inbound = outbound).
- Sign off every commit (`git commit -s`), certifying the [Developer Certificate of Origin](https://developercertificate.org/): you wrote the change or have the right to submit it under that licence.
- Code in `app/engine/` must not import from AGPL parts of the repo; keep the engine self-contained so it stays reusable.

## Workflow
- Branch from `dev` and open the pull request against `dev`; `dev` is promoted to `main` by its own pull request.
- CI (pytest, web lint, tests and build) must pass before merge.
- Track work in GitHub issues, not in TODO files.
