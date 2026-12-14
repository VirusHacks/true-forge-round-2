#!/bin/bash
# First boot of the MSME Close Desk server (Amazon Linux 2023, arm64): Docker, Compose, Buildx and 2 GB of swap.
set -euxo pipefail
dnf install -y docker tar gzip
systemctl enable --now docker
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL -o /usr/local/lib/docker/cli-plugins/docker-compose \
  https://github.com/docker/compose/releases/download/v5.8.1/docker-compose-linux-aarch64
curl -fsSL -o /usr/local/lib/docker/cli-plugins/docker-buildx \
  https://github.com/docker/buildx/releases/download/v0.39.1/buildx-v0.39.1.linux-arm64
chmod +x /usr/local/lib/docker/cli-plugins/*
if [ ! -f /swapfile ]; then fallocate -l 2G /swapfile; chmod 600 /swapfile; mkswap /swapfile; swapon /swapfile;
  echo '/swapfile none swap sw 0 0' >> /etc/fstab; fi
mkdir -p /opt/closedesk
touch /opt/closedesk/.bootstrapped
