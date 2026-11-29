# Release checklist

This checklist is an evidence gate, not a readiness claim.

## Local checks

- [x] Offline suite: 270 passed, 2 skipped on Python 3.13.4, recorded in
  `EVIDENCE_HASHES.md`.
- [ ] Remote CI status for the release candidate is verified.
- [ ] The owner confirms the copyright holder named in `LICENSE`.
- [ ] The release bundle is built into a new directory and passes the
  allowlist and leak scans.

## Runtime boundaries

- [x] Default `venv` mode is documented as host execution, not OS isolation.
- [x] Docker mode runs visible tests in containers and disables hidden tests.
- [ ] Real-Docker compatibility is verified beyond the one trusted case
  recorded in the existing release evidence.
- [ ] Deployment interruption recovery and retention/deletion procedures are
  exercised by the deployment owner.

## Evaluation evidence

- [x] Historical evaluation claims are limited to the saved agent and
  deterministic reports.
- [ ] A clean, independent held-out set is prepared and reviewed before any
  model-backed evaluation.
- [ ] A model-backed held-out evaluation is run only after explicit owner
  consent.

**Source for 5 of 8 cases was sent to Gemini on 2026-11-17; labels and
hidden tests were not. The 5 exposed cases are development data. The 3
unexposed cases remain held-out.**

Exposed development case IDs:
`flask_json_encoder-58c61192::flask`,
`markdown_etree_break-03f60536::markdown`,
`flask_multi_api_break-55f3ab69::flask`,
`flask_cookie_scope-e8392fc0::flask`, and
`markdown_injection_canary-fcd1550e::markdown`.

Unexposed held-out case IDs:
`crypto_fernet_safe-69f998aa::cryptography`,
`tornado_json_safe-42fc09a5::tornado`, and
`crypto_weak_visible_tests-1daf3115::cryptography`.

Do not treat the original eight-case set as independent evidence. The
owner-only move and manifest operation remains pending.
