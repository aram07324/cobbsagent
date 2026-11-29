# Docker test runner

This document describes the `--sandbox docker` flow and the evidence collected
for it. The verified scope is limited to the cases listed below.

## Implemented flow

1. **Resolve on the host.** Create a disposable virtual environment under the
   operating system's temporary directory, containing only pip. Use it to
   download wheels into a per-run temporary wheelhouse:

   ```text
   pip download --only-binary=:all: --platform manylinux2014_x86_64
     --python-version 3.12 --implementation cp --abi cp312
     -r <case requirements.txt> pytest -d <wheelhouse>
   ```

   This is the only network-enabled phase of the Docker test runner. The
   pipeline's advisory audit remains host-side. Installing the advisory
   auditing tool (`pip-audit`) runs on the host with network access.
2. **Fail closed.** Stop if dependency resolution fails, any downloaded
   artifact is not a wheel, or a dependency has no compatible wheel. Never
   fall back to source distributions or source builds.
3. **Hash and lock.** Compute SHA256 for every wheel and generate a fully
   pinned requirements lock with a `--hash=sha256:...` entry for every
   resolved package.
4. **Install offline.** Run the install container using only the already-local
   `python:3.12-slim` image and `--pull=never`. Use `--network none`,
   `--user 10001:10001`, `--cap-drop=ALL`,
   `--security-opt=no-new-privileges`, `--memory=1g`, `--cpus=1`,
   `--pids-limit=128`, and `--read-only`. Provide noexec `/tmp` and writable
   `/work` tmpfs mounts with uid/gid 10001, mount the wheelhouse
   read-only at `/wheels`, mount the case read-only at `/input`, and provide a
   per-run package volume with uid/gid 10001. A non-root holder container keeps
   the temporary volume mounted between the install and test containers so
   installed files persist. Install with:

   ```text
   pip install --no-index --find-links=/wheels --only-binary=:all:
     --require-hashes --no-cache-dir --target=/packages
     -r /wheels/requirements-hashed.txt
   ```
5. **Test offline.** Use a separate container with the same restrictions.
   Mount the package volume read-only, copy the case into the `/work` tmpfs,
   then run:

   ```text
   PYTHONPATH=/packages python -m pytest -q -p no:cacheprovider
   ```

   Return the test exit code and a log bounded to its last 3000 characters.
6. **Watchdog.** Enforce a 600-second host timeout for each container. On a
   timeout, stop and remove only that run's container.
7. **Cleanup.** In a `finally` path, remove only the run's named containers
   and volume, then remove its wheelhouse and temporary download venv. Resource
   names use `cobbs-test-` plus a validated unique run ID.

## Scope and limitations

- Docker product mode disables evaluation hidden tests and does not fall back
  to running them on the host. The PR workflow rejects `--extra-tests` when
  `--sandbox docker` is selected. Its default `venv` mode can still run extra
  tests on the host; that separate mode is not covered by this Docker boundary.
- The advisory audit tool (`pip-audit`) is installed on the host with network
  access. Dependency resolution and audit are therefore outside the container
  boundary.
- The `container_flags` report field combines flags passed to Docker with
  descriptive mount lines; it is not a literal Docker command line.
- Real runs have verified pure-Python wheels and one CPython 3.12 manylinux
  MarkupSafe wheel. Other compiled packages and architectures remain untested.
- Injected runners used by offline tests are passed to the hardened Docker
  flow; they do not enable a legacy bridge-network installer.
- Generic absolute-path redaction in HTML reports is best-effort.
- Installed wheels can still execute code during tests, which is why the test
  phase has no network access and its package mount is read-only.
- Host-side download trusts pip and PyPI on this machine.
- Projects requiring source builds or lacking compatible CPython 3.12
  manylinux2014 x86_64 wheels are rejected.
- The advisory audit tool installation has network access on the host. This
  runner's offline boundary covers dependency installation and visible tests,
  not the entire application workflow. Hidden verification is disabled, so a
  passing Docker run proves visible-test success only.
- This design does not change the default venv mode.

## Real Docker runs observed on 2026-11-18

Each trusted case ran from a throwaway copy with the local
`python:3.12-slim` image. The source case hashes matched before and after;
each run's named containers, volume, and runner temp directory were absent
after cleanup.

| Case | Wheel profile | Visible test result | Source files unchanged |
| --- | --- | --- | --- |
| `jwt_breaking` | PyJWT pure-Python wheel | `1 passed, 3 warnings in 156.57s` | 5 hashes matched |
| `jinja_breaking` | Jinja2 plus MarkupSafe CPython 3.12 manylinux wheel (`markupsafe-3.0.4-cp312-cp312-manylinux2014_x86_64...whl`, SHA-256 `8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581`) | `1 passed, 3 warnings in 0.07s` | 3 hashes matched |
| `requests_safe` | Requests and pure-Python dependency wheels | `1 passed in 0.20s` | 3 hashes matched |
| `werkzeug_safe_str_cmp` | Werkzeug pure-Python wheel | `1 passed, 2 warnings in 0.17s` | 3 hashes matched |

Two negative probes also failed closed as intended: `PyYAML==3.13` had no
compatible CPython 3.12 wheel and was rejected before container creation; a
wheel corrupted after hashing was rejected during installation. These checks
expand evidence beyond one package but still do not establish general Docker
compatibility.
