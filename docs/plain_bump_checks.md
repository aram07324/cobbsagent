# E6 plain-bump checks

Run date: 2026-11-17 (UTC). Each case was copied to an OS temporary directory, given a separate virtual environment, and tested after changing only its pinned package requirement. Targets are the highest package-specific fixed versions reported by both verified E4 sources (`current` and `pip-audit`).

Python: 3.13.4. The visible command was `python -m pytest -q -p no:cacheprovider test_app.py` using each case's virtual-environment interpreter. No hidden tests or agent/model calls were made.

| Case | Original pin | Bump pin | Visible-test output |
|---|---|---|---|
| `certifi_safe` | `certifi==2022.12.7` | `certifi==2026.10.18` | `. [100%]`; `1 passed in 0.04s` |
| `idna_safe` | `idna==3.4` | `idna==3.15` | `. [100%]`; `1 passed in 0.05s` |
| `sqlparse_safe` | `sqlparse==0.4.1` | `sqlparse==0.6.0` | `. [100%]`; `1 passed in 0.10s` |
| `requests_safe` | `requests==2.25.0` | `requests==2.33.0` | `. [100%]`; `1 passed in 0.65s` |

All four package installs and visible-test commands succeeded. SHA-256 snapshots of every file in the four original evaluation folders matched before and after the checks (`original_eval_hashes_unchanged: true`).

The throwaway copies, virtual environments, and machine-readable command results are under <temp>\cobbsagent_e6_plain_bumps_20261117_101258. These visible tests establish only that the listed tests passed after a plain requirement bump; they do not establish hidden-test verification or a broader lifecycle result.
