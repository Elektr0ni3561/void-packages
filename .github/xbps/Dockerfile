ARG BASE=ghcr.io/void-linux/void-glibc-full:latest
# The workflow supplies the tagged signing image as BASE.
# hadolint ignore=DL3006
FROM ${BASE}

ARG REFRESH
RUN echo "Void repository snapshot: $REFRESH" && \
    xbps-install -Sy xbps && xbps-install -yu && \
    xbps-install -y bash git curl shadow util-linux tar && \
    rm -rf /var/cache/xbps/* && \
    (grep -q '^xbuilder:' /etc/group || groupadd -r xbuilder) && \
    helper="$(command -v xbps-uchroot)" && \
    chown root:xbuilder "$helper" && chmod 4750 "$helper"

ARG BUILDER_UID
RUN useradd -l -m -G xbuilder -u "$BUILDER_UID" -s /bin/bash builder
USER builder
ENV HOME=/home/builder
WORKDIR /work
