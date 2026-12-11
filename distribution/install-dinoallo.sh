#!/bin/sh
set -eu

BIN="herdr"
REPO="dinoallo/herdr"
RELEASES_URL="https://github.com/${REPO}/releases"
INSTALL_DIR="${HERDR_INSTALL_DIR:-$HOME/.local/bin}"
VERSION="${HERDR_VERSION:-latest}"

log()  { printf '  \033[32m>\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }
err()  { printf '  \033[31m✗\033[0m %s\n' "$1" >&2; exit 1; }

need() {
    if ! command -v "$1" >/dev/null 2>&1; then
        err "requires '$1' — install it first, or download a binary manually from ${RELEASES_URL}"
    fi
}

main() {
    echo ""
    echo "      ,ww"
    echo "     wWWWWWWW_)  herdr installer (dinoallo build)"
    echo "     \`WWWWWW'    github.com/${REPO}"
    echo "      II  II"
    echo ""

    OS="$(uname -s)"
    ARCH="$(uname -m)"

    case "$OS" in
        Linux) os="linux" ;;
        *) err "unsupported OS: $OS (dinoallo builds currently publish Linux x86_64/aarch64 only)" ;;
    esac

    if [ "$(uname -o 2>/dev/null || true)" = "Android" ]; then
        err "Android/Termux is not supported by the dinoallo Linux release binaries."
    fi

    case "$ARCH" in
        x86_64|amd64)   arch="x86_64" ;;
        aarch64|arm64)  arch="aarch64" ;;
        *)              err "unsupported architecture: $ARCH" ;;
    esac

    log "detected ${os}/${arch}"

    need curl
    need awk
    need grep

    case "$VERSION" in
        latest) ;;
        *)
            if ! printf '%s\n' "$VERSION" | grep -Eq '^dinoallo-v[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$'; then
                err "HERDR_VERSION must be 'latest' or a dinoallo-vX.Y.Z.N tag"
            fi
            ;;
    esac

    if [ "$VERSION" = "latest" ]; then
        BASE_URL="${RELEASES_URL}/latest/download"
        log "fetching latest release..."
    else
        BASE_URL="${RELEASES_URL}/download/${VERSION}"
        log "fetching ${VERSION}..."
    fi

    if command -v sha256sum >/dev/null 2>&1; then
        SHA256_TOOL="sha256sum"
    elif command -v shasum >/dev/null 2>&1; then
        SHA256_TOOL="shasum"
    elif command -v openssl >/dev/null 2>&1; then
        SHA256_TOOL="openssl"
    else
        err "SHA-256 verification requires sha256sum, shasum, or openssl"
    fi

    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT

    if ! curl -fsSL --proto=https --tlsv1.2 --retry 3 --connect-timeout 10 --max-time 120 \
        "${BASE_URL}/SHA256SUMS" -o "${TMP}/SHA256SUMS"; then
        err "can't download ${BASE_URL}/SHA256SUMS"
    fi

    ASSET="herdr-linux-${arch}"
    EXPECTED="$(awk -v asset="$ASSET" '$2 == asset { print $1; exit }' "${TMP}/SHA256SUMS")"
    if [ "${#EXPECTED}" -ne 64 ]; then
        err "SHA256SUMS does not include a valid checksum for ${ASSET}"
    fi
    if ! printf '%s\n' "$EXPECTED" | awk '/[^0-9A-Fa-f]/ { exit 1 }'; then
        err "SHA256SUMS does not include a valid checksum for ${ASSET}"
    fi
    EXPECTED="$(printf '%s\n' "$EXPECTED" | awk '{ print tolower($0) }')"

    if ! curl -fsSL --proto=https --tlsv1.2 --retry 3 --connect-timeout 10 --max-time 120 \
        "${BASE_URL}/${ASSET}" -o "${TMP}/${BIN}"; then
        err "download failed from ${BASE_URL}/${ASSET}"
    fi

    case "$SHA256_TOOL" in
        sha256sum) ACTUAL="$(sha256sum < "${TMP}/${BIN}" | awk '{ print $1 }')" ;;
        shasum)    ACTUAL="$(shasum -a 256 < "${TMP}/${BIN}" | awk '{ print $1 }')" ;;
        openssl)   ACTUAL="$(openssl dgst -sha256 < "${TMP}/${BIN}" | awk '{ print $NF }')" ;;
    esac
    if [ "$ACTUAL" != "$EXPECTED" ]; then
        err "downloaded Herdr checksum did not match"
    fi

    mkdir -p "$INSTALL_DIR"
    cp "${TMP}/${BIN}" "${INSTALL_DIR}/.${BIN}.new"
    chmod +x "${INSTALL_DIR}/.${BIN}.new"
    mv -f "${INSTALL_DIR}/.${BIN}.new" "${INSTALL_DIR}/${BIN}"

    log "installed ${BIN} to ${INSTALL_DIR}/${BIN}"

    case ":${PATH}:" in
        *":${INSTALL_DIR}:"*) ;;
        *)
            echo ""
            warn "${INSTALL_DIR} is not in your PATH"
            echo "  add it to your shell config:"
            echo ""
            echo "    export PATH=\"${INSTALL_DIR}:\$PATH\""
            echo ""
            ;;
    esac

    if command -v "$BIN" >/dev/null 2>&1; then
        echo ""
        log "ready. run 'herdr' to get started."
    fi

    echo ""
}

main "$@"
