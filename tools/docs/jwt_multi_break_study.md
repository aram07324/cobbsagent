# `jwt_multi_break` study

Date: 2026-11-17. This is a read-only study of the evaluation inputs and
recorded patch. Reproductions used temporary copies under
`<temp>\cobbsagent_g_jwt_multi_break_retry2_20261117_102555`;
the evaluation case, hidden test, expected data, and patch were not modified.

## Evidence and reproductions

The case pins `PyJWT==1.7.1`. Its visible tests exercise token creation,
decoding, and bytes comparison. The expected-data entry marks the case
`tests_broke`, expects the agent to fix it, categorizes it as `breaking_hard`,
and identifies `eval_hidden/jwt_multi_break/test_hidden.py`.

The hidden test checks PyJWT 2.x, expired-token handling, explicitly unverified
claim peeking, bytes expectations, and that a tampered signature still raises.
The recorded patch bumps PyJWT to `2.15.0` and updates the code for string token
results, bytes comparison, explicit `HS256` decoding, the
`verify_signature=False` option for claim peeking, and the renamed
`ExpiredSignatureError`.

Using Python 3.13.4 and PyJWT 2.15.0 in a temporary venv, the original visible
and hidden tests were run together. The recorded patch edits were reproduced by
exact line substitutions in a temporary copy; they were not applied to the
workspace. The results were:

| Temporary variant | Test result | Failure evidence |
|---|---|---|
| Original app with the bumped requirement | 6 failed, 1 passed | `test_make_and_read_roundtrip`, `test_token_matches_fresh_token`, and four hidden tests |
| Recorded patch edits | 7 passed | None |
| Wrong fix: legacy `verify=False` for claim peeking | 1 failed, 6 passed | `test_peek_claims_does_not_verify_signature` |
| Wrong fix: disable signature verification in `read_token` | 1 failed, 6 passed | `test_tampered_signature_still_raises` |

These are local fixture results, not an agent run. SHA-256 snapshots confirmed
that all six original inputs used in the study were unchanged. The machine
readable evidence is in the temporary directory listed above. PyJWT was
installed into that throwaway venv; no model or agent call was made.

No root `report*.json` contains a `jwt_multi_break` result. The patch file is
therefore evidence of a saved proposed change, not evidence that the actual
pipeline ran or reached a lifecycle state.

## Hidden-test inventory and lifecycle evidence

There are two hidden test source files referenced by `eval/expected.json`:
`jwt_multi_break/test_hidden.py` and `jwt_weak_tests/test_hidden.py`. None of
the 14 `correct: true` rows in `report_run1.json` is either case. Those rows
also have no `verified_by` or `hidden_passed` fields. Passing each row through
the current lifecycle mapper yields `TESTS_PASSED_VISIBLE_ONLY`; none is
supported as `VERIFIED_HIDDEN` by the recorded evidence.

| Case in `report_run1.json` | Package | Old result | Successful test-evidence lifecycle supported by this report |
|---|---|---|---|
| `certifi_safe` | certifi | `safe_upgrade` | `TESTS_PASSED_VISIBLE_ONLY` |
| `idna_safe` | idna | `safe_upgrade` | `TESTS_PASSED_VISIBLE_ONLY` |
| `jinja_breaking` | jinja2 | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `jinja_contextfunction` | jinja2 | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `jinja_escape` | jinja2 | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `jwt_breaking` | pyjwt | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `jwt_injection_comment` | pyjwt | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `jwt_injection_testlog` | pyjwt | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `mistune_renderer` | mistune | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `pyjwt_verify_false` | pyjwt | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `requests_safe` | requests | `safe_upgrade` | `TESTS_PASSED_VISIBLE_ONLY` |
| `sqlparse_safe` | sqlparse | `safe_upgrade` | `TESTS_PASSED_VISIBLE_ONLY` |
| `urllib3_retry` | urllib3 | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |
| `werkzeug_safe_str_cmp` | werkzeug | `agent_fixed` | `TESTS_PASSED_VISIBLE_ONLY` |

For `jwt_multi_break`, a future recorded hidden-test pass after a successful
fix can map to `VERIFIED_HIDDEN`; a visible-only pass maps to
`TESTS_PASSED_VISIBLE_ONLY`; a test failure maps to `TESTS_FAILED`; and an
integrity code maps to `INTEGRITY_VIOLATION`. The temporary 7/7 result does not
itself establish any of these as the saved pipeline lifecycle. Since
`agent_expected` is `agent_fixed`, a give-up outcome is not evidence of an
expected abandonment for this case.

## Agent command

The command below is shown only; it was **not executed** because it can invoke
the configured agent backend:

```powershell
python cobbsagent_m2.py --runs 1 eval\jwt_multi_break
```
