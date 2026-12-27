#!/bin/sh
# Prepares a THROWAWAY Ubuntu 24.04 machine for drill.py. It installs packages and loosens one system setting: do not run it on a machine you keep.
set -eu
cd "$(dirname "$0")"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ca-certificates curl git iproute2 libatomic1 python3-venv util-linux >/dev/null

# Ubuntu does not let ordinary users make the private view of the disk that hides the judge from the program.
if [ -e /proc/sys/kernel/apparmor_restrict_unprivileged_userns ]; then sudo sysctl -q kernel.apparmor_restrict_unprivileged_userns=0; fi

# Go builds the original, which is only needed for comparison.
case "$(uname -m)" in
  x86_64) arch=amd64 sum=1153d3d50e0ac764b447adfe05c2bcf08e889d42a02e0fe0259bd47f6733ad7f ;;
  aarch64) arch=arm64 sum=ef758ae7c6cf9267c9c0ef080b8965f453d89ab2d25d9eb22de4405925238768 ;;
  *) echo "no Go digest for $(uname -m)" >&2; exit 1 ;;
esac
file=$(mktemp)
curl -fsSL "https://go.dev/dl/go1.26.4.linux-$arch.tar.gz" -o "$file"
echo "$sum  $file" | sha256sum -c --quiet
sudo rm -rf /usr/local/go
sudo tar xzf "$file" -C /usr/local
sudo ln -sf /usr/local/go/bin/go /usr/local/bin/go
rm "$file"

# The browser that belongs to the pinned Playwright.
venv=$(mktemp -d)
python3 -m venv "$venv"
"$venv/bin/pip" install -q --disable-pip-version-check --only-binary :all: --require-hashes -r judge.lock
sudo "$venv/bin/playwright" install-deps chromium >/dev/null
"$venv/bin/playwright" install chromium >/dev/null
rm -rf "$venv"
go version
