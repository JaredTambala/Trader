ARG TRADER_CODING_IMAGE
FROM ${TRADER_CODING_IMAGE} AS editor
# Upstream Linux/amd64 standalone distribution.
ADD --checksum=sha256:cf7e82ca5fe1df664d43a43d900c3c9710f8f3403a5e8d0e18f6a12d10d7401b https://github.com/coder/code-server/releases/download/v4.146.0/code-server-4.146.0-linux-amd64.tar.gz /tmp/editor.tar.gz
RUN mkdir /opt/editor && tar -xzf /tmp/editor.tar.gz --strip-components=1 -C /opt/editor

FROM ${TRADER_CODING_IMAGE}
COPY --from=editor /opt/editor /opt/editor
ENV HOME=/home/researcher
WORKDIR /workspace
ENTRYPOINT ["/opt/editor/bin/code-server"]
CMD ["--socket", "/home/researcher/editor.sock", "--socket-mode", "0600", "--auth", "password", "--disable-telemetry", "--disable-update-check", "/workspace"]
