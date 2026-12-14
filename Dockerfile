# Multi-stage build for Range Provisioner CLI
FROM python:3.12-slim AS builder

WORKDIR /build

COPY requirements.txt setup.py ./
COPY src/ ./src/

RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim AS runtime

ARG YQ_VERSION=v4.54.3

LABEL org.opencontainers.image.title="range-provisioner" \
      org.opencontainers.image.description="Cyber Range Orchestration CLI for OpenStack Heat, Swift, and Apache Guacamole"

# Install runtime utilities (wget, yq) and configure non-root user
RUN apt-get update \
    && apt-get install -y --no-install-recommends wget ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && arch="$(dpkg --print-architecture)" \
    && wget -qO /usr/local/bin/yq "https://github.com/mikefarah/yq/releases/download/${YQ_VERSION}/yq_linux_${arch}" \
    && chmod +x /usr/local/bin/yq \
    && groupadd --gid 10001 provisioner \
    && useradd --uid 10001 --gid 10001 --create-home --shell /bin/bash provisioner \
    && mkdir -p /workspace \
    && chown -R provisioner:provisioner /workspace

COPY --from=builder /install /usr/local

USER provisioner
WORKDIR /workspace

ENV PYTHONUNBUFFERED=1 \
    RANGE_WORKDIR=/workspace

ENTRYPOINT ["range-provisioner"]
CMD ["--help"]
