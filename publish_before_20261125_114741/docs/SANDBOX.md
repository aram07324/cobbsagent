# Test sandbox modes

Milestone two defaults to the existing host virtual environment:

```powershell
python cobbsagent_m2.py eval
```

This mode is not an OS sandbox. Project installation and tests run as the
current host user and can use that user's environment, filesystem, network,
and processes.

To select the Docker test runner:

```powershell
python cobbsagent_m2.py --sandbox docker eval
```

The only supported image is `python:3.12-slim`; it must already be present
locally. Docker commands use `--pull=never`. The host creates a disposable
pip environment and downloads only wheels compatible with CPython 3.12 on
manylinux2014 x86_64. Every wheel is SHA256-hashed and included in a pinned
requirements lock. Resolution fails closed if a dependency has no compatible
wheel or any downloaded artifact is not a wheel.

Installation and visible tests run in separate containers with networking
disabled, user `10001:10001`, all capabilities dropped,
`no-new-privileges`, a read-only root filesystem, CPU/memory/process limits,
and noexec `/tmp` and `/work` tmpfs mounts. The wheelhouse, case, and package
mounts are read-only where used; the per-run package volume is writable only
during installation. A non-root holder container keeps that temporary volume
mounted between install and test containers. Run-named containers, the
package volume, wheelhouse, and temporary pip environment are removed at the
end of the run, including failure and timeout paths.

This Docker boundary covers visible tests only. Hidden tests and
`--extra-tests` continue to use their existing host execution paths. Advisory
auditing also remains host-side. Projects requiring source builds or lacking
compatible CPython 3.12 manylinux2014 x86_64 wheels are rejected. The default
mode remains the unisolated host venv.

Evidence so far: the real runner passed visible tests on one throwaway copy of
the trusted `eval\jwt_breaking` case. A PyYAML 3.13 sdist-only probe was
rejected before any container was created, and a deliberately corrupted wheel
was rejected by hash verification during container installation. These
results do not establish compatibility with other projects.
