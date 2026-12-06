FROM node:24-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS build
WORKDIR /opt/pi
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --omit=dev --no-audit --no-fund
ADD --checksum=sha256:54268ab4643c00a290a29b0086066d64b3f56236dd805ec64629a86f9bd29fd0 \
    https://github.com/BurntSushi/ripgrep/releases/download/16.0.0/ripgrep-16.0.0-x86_64-unknown-linux-musl.tar.gz /tmp/rg.tar.gz
ADD --checksum=sha256:7e2d07fa2b8807642aaec67b7e2972a9fbe4db26fcb340a7372392db42b26694 \
    https://github.com/sharkdp/fd/releases/download/v10.5.2/fd-v10.5.2-x86_64-unknown-linux-musl.tar.gz /tmp/fd.tar.gz
RUN tar -xzf /tmp/rg.tar.gz -C /tmp \
 && tar -xzf /tmp/fd.tar.gz -C /tmp \
 && install -m 0555 /tmp/ripgrep-16.0.0-x86_64-unknown-linux-musl/rg /tmp/fd-v10.5.2-x86_64-unknown-linux-musl/fd /usr/local/bin/

# Distroless: no shell and no package manager in the image pi runs in.
FROM gcr.io/distroless/nodejs24-debian12:nonroot@sha256:14d42e2511532589a7c7e01a753667a74fcc96266e137e8125006b87b0c32d0a
COPY --from=build /opt/pi/node_modules /opt/pi/node_modules
COPY --from=build /usr/local/bin/rg /usr/local/bin/fd /usr/local/bin/
ENV PI_CODING_AGENT_DIR=/opt/pi-agent \
    PI_OFFLINE=1 \
    PI_SKIP_VERSION_CHECK=1 \
    PI_TELEMETRY=0 \
    HOME=/tmp
WORKDIR /bundle
ENTRYPOINT ["/nodejs/bin/node", "/opt/pi/node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js"]
