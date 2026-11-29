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
   pipeline's advisory audit remains host-side.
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

- Hidden tests and `--extra-tests` are not run in Docker yet; they continue to
  run on the host.
- Installed wheels can still execute code during tests, which is why the test
  phase has no network access and its package mount is read-only.
- Host-side download trusts pip and PyPI on this machine.
- Projects requiring source builds or lacking compatible CPython 3.12
  manylinux2014 x86_64 wheels are rejected.
- A real Docker run passed on a throwaway copy of the trusted
  `eval\jwt_breaking` case. The sdist-only PyYAML 3.13 probe failed resolution
  before a container was created, and a wheel modified after hashing was
  rejected by pip inside the install container.
- Hidden tests and `--extra-tests` continue to run on the host. The advisory
  audit remains host-side; this runner's offline boundary covers dependency
  installation and visible tests, not the entire application workflow.
- Verification covers one trusted case and two negative probes only; behavior
  for other projects remains unconfirmed.
- This design does not change the default venv mode.
