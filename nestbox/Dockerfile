# Nestbox app: the released Nestbox binary, checked against the release's signed SHA256SUMS, on the HA base image.
# ARGs used in FROM lines must come before the first FROM.
ARG BUILD_ARCH=amd64

FROM ghcr.io/home-assistant/${BUILD_ARCH}-base:3.24 AS fetch
# The release this app version ships, its Linux binaries' SHA-256 (one per architecture) and the release
# public key (base64 of the 32-byte ed25519 key; nestbox's builtinKeys). They change only as
# docs/development.md says.
ARG NESTBOX_VERSION=0.4.1
ARG NESTBOX_SHA256_AMD64=92083d635ad1c9da32053adac81877ea8f0abe9381e1db6916891bd5ba6eeb79
ARG NESTBOX_SHA256_AARCH64=dc578ebb0a6bd00950c291ed375376e1f108b30f80cbb860592f47711dfc5c9b
ARG NESTBOX_RELEASE_KEY=e565WdsCR+n35p/03Qoz+sZTfqwqKoS8LOkZST0JijY=
ARG BUILD_ARCH
RUN apk add --no-cache curl openssl
WORKDIR /fetch
# Signed message (nestbox releases.SignedMessage): "nestbox release signature 1\nversion <v>\n" + SHA256SUMS.
# Signature line: "ed25519 <first 16 hex of sha256(key)> <base64 signature>".
RUN set -eu; \
    case "$BUILD_ARCH" in \
      amd64) bin=nestbox-linux-amd64; want=$NESTBOX_SHA256_AMD64 ;; \
      aarch64) bin=nestbox-linux-arm64; want=$NESTBOX_SHA256_AARCH64 ;; \
      *) echo "unsupported arch $BUILD_ARCH" >&2; exit 1 ;; \
    esac; \
    base="https://github.com/KitSprout/nestbox/releases/download/v${NESTBOX_VERSION}"; \
    for f in "$bin" SHA256SUMS SHA256SUMS.sig; do curl -fsSL --retry 3 -o "$f" "$base/$f"; done; \
    printf %s "$NESTBOX_RELEASE_KEY" | base64 -d > key.raw; \
    [ "$(wc -c < key.raw)" -eq 32 ]; \
    { printf '\060\052\060\005\006\003\053\145\160\003\041\000'; cat key.raw; } > key.der; \
    openssl pkey -pubin -inform DER -in key.der -out key.pem; \
    id=$(sha256sum key.raw | cut -c1-16); \
    awk -v id="$id" '$1 == "ed25519" && $2 == id { print $3; exit }' SHA256SUMS.sig | base64 -d > sig.bin; \
    [ "$(wc -c < sig.bin)" -eq 64 ]; \
    { printf 'nestbox release signature 1\nversion %s\n' "$NESTBOX_VERSION"; cat SHA256SUMS; } > signed.msg; \
    openssl pkeyutl -verify -pubin -inkey key.pem -rawin -in signed.msg -sigfile sig.bin; \
    listed=$(awk -v f="$bin" '$2 == f { print $1 }' SHA256SUMS); \
    actual=$(sha256sum "$bin" | cut -d' ' -f1); \
    [ "$listed" = "$want" ] || { echo "SHA256SUMS lists $listed for $bin, expected $want" >&2; exit 1; }; \
    [ "$actual" = "$want" ] || { echo "$bin has SHA-256 $actual, expected $want" >&2; exit 1; }; \
    install -D -m 755 "$bin" /out/nestbox; \
    printf '%s\n' "$NESTBOX_VERSION" > /out/VERSION
# The Home Assistant CLI (`ha`), for the option supervisor_api: a pinned release, checked against the SHA-256 of
# each architecture's binary (the release publishes no checksum file; the values are GitHub's asset digests).
ARG HA_CLI_VERSION=6.2.0
ARG HA_CLI_SHA256_AMD64=ab21ef90a4f3b1f3425a81f10555b87cb94aa6ddc00651924af02f82dd0898a6
ARG HA_CLI_SHA256_AARCH64=3ab09aeb4d11b359759ce298133de509eeba7e8a02193256652c3e1d6934480f
RUN set -eu; \
    case "$BUILD_ARCH" in \
      amd64) want=$HA_CLI_SHA256_AMD64 ;; \
      aarch64) want=$HA_CLI_SHA256_AARCH64 ;; \
    esac; \
    curl -fsSL --retry 3 -o ha "https://github.com/home-assistant/cli/releases/download/${HA_CLI_VERSION}/ha_${BUILD_ARCH}"; \
    actual=$(sha256sum ha | cut -d' ' -f1); \
    [ "$actual" = "$want" ] || { echo "ha_${BUILD_ARCH} has SHA-256 $actual, expected $want" >&2; exit 1; }; \
    install -D -m 755 ha /out/ha

FROM ghcr.io/home-assistant/${BUILD_ARCH}-base:3.24
# ttyd + tmux: the panel terminal (setup, Claude conversations as tmux windows, a shell); nginx: the ingress
# front (accepts only 172.30.32.2). jq: app options and status; bash: the shell after Claude exits.
# ripgrep libgcc libstdc++: Claude Code (musl) on Alpine; git: sessions. websocat: Home Assistant's WebSocket for
# the entities and runs (ha-bridge). python3: extensions, such as dashboard, which cannot be added without it or uv.
RUN apk add --no-cache ttyd tmux nginx jq bash ripgrep libgcc libstdc++ git websocat python3 \
 && python3 --version && ttyd --version && websocat --version && tmux -V && nginx -v && nginx -V 2>&1 | grep -q http_sub_module
COPY --from=fetch /out/nestbox /usr/local/bin/nestbox
COPY --from=fetch /out/VERSION /opt/nestbox/VERSION
COPY --from=fetch /out/ha /usr/local/bin/ha
COPY rootfs /
# The app's own files as the Supervisor built it from: the first app makes the apps of further accounts from them
# (copies.sh), in the local apps folder.
COPY . /opt/nestbox/app-source/
RUN chmod 755 /etc/s6-overlay/s6-rc.d/*/run /opt/nestbox/*.sh /opt/nestbox/*.bash /opt/nestbox/bin/* \
 && chmod 644 /etc/profile.d/nestbox.sh /etc/nestbox/tmux.conf /opt/nestbox/env.sh /etc/claude-code/managed-settings.json \
 && /usr/local/bin/nestbox version | grep -F "$(cat /opt/nestbox/VERSION)" \
 && /usr/local/bin/ha --help >/dev/null
# NESTBOX_SYSTEM_SERVICE=s6 makes Nestbox run as the Home Assistant app: data in /data/nestbox,
# Claude Code's config in /data/claude-config, no self-update (the app version brings Nestbox's).
ENV HOME=/data/home USE_BUILTIN_RIPGREP=0 NESTBOX_SYSTEM_SERVICE=s6
