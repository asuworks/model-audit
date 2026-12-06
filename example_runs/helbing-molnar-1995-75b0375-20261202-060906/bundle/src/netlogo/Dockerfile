FROM debian:bookworm-slim

ARG NETLOGO_VERSION=7.0.4
ARG NETLOGO_SHA256=75636b8469ea4995ec051cfbc91e525f171be84b8f959b86bc080fbff702dfbc
ARG NETLOGO_URL=https://github.com/NetLogo/NetLogo/releases/download/v${NETLOGO_VERSION}/NetLogo-${NETLOGO_VERSION}-64.tgz

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates curl bash tar coreutils \
  && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/netlogo \
  && curl -fsSL "$NETLOGO_URL" -o /tmp/netlogo.tgz \
  && echo "$NETLOGO_SHA256  /tmp/netlogo.tgz" | sha256sum -c - \
  && tar -xzf /tmp/netlogo.tgz -C /opt/netlogo --strip-components=1 \
  && rm -f /tmp/netlogo.tgz

ENV JAVA_HOME="/opt/netlogo/lib/runtime"
ENV PATH="/opt/netlogo/lib/runtime/bin:/opt/netlogo:${PATH}"

WORKDIR /workspace
