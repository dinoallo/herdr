# dinoallo herdr builds

Personal Linux builds of [herdr](https://github.com/herdrdev/herdr), published from
`dinoallo/herdr` under `dinoallo-vX.Y.Z.N` tags. `X.Y.Z` is the upstream baseline
version and `N` is the personal revision.

## Install

Linux x86_64 or aarch64:

```sh
curl -fsSL https://raw.githubusercontent.com/dinoallo/herdr/master/distribution/install-dinoallo.sh | sh
```

Releases also attach the installer, so the release URL works once a release includes
`install-dinoallo.sh`:

```sh
curl -fsSL https://github.com/dinoallo/herdr/releases/latest/download/install-dinoallo.sh | sh
```

Pin a build:

```sh
curl -fsSL https://raw.githubusercontent.com/dinoallo/herdr/master/distribution/install-dinoallo.sh \
  | HERDR_VERSION=dinoallo-v0.9.5.1 sh
```

Set `HERDR_INSTALL_DIR` to change the install directory (default: `$HOME/.local/bin`).

## Verification

The installer downloads `SHA256SUMS` from the same release and verifies the binary
with `sha256sum`, `shasum`, or `openssl` before replacing an existing binary.

## Platform support

Only Linux x86_64 and aarch64 static musl binaries are published. macOS and Windows
builds are not part of this release workflow.

## Updates

Re-run the installer to install the latest or a pinned build. Startup update detection
and `herdr update` still use the upstream update manifest; fork-specific update
metadata is not wired up yet.
