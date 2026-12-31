# HerbOS update server

This directory runs the HerbOS software-update server. TVs do not talk to this process over plain HTTP. They fetch a signed manifest from `https://herbos.duckdns.org`, download the matching package, and install it only after the SHA-256 and Ed25519 signature check out.

The TV refuses a non-HTTPS update URL. Settings cannot change the update server. `etc/rltv/ota.conf` is also left in place during an update, so a TV keeps the server address and public key that were baked into the ISO it was installed from.

## What the server does

The container serves the OTA API on port 8765:

- `GET /api/v1/ota/health` reports server status, the public URL, and the latest version on each channel.
- `GET /api/v1/ota/<channel>/manifest.json` returns the signed manifest for `stable`, `beta`, or `development`.
- `GET /api/v1/ota/<channel>/releases/<version>/download` streams the package and supports HTTP Range requests.

Published files live in `ota-server/data/`. That directory is local state and is not committed.

The Compose file binds the container to `127.0.0.1:8765`. A reverse proxy on the same machine terminates HTTPS and forwards requests to that port.

## Signing keys

Updates are signed with an Ed25519 keypair:

- Private key: `ota-server/keys/rltv-ota-signing.key`. Keep this file on the release host only. It is gitignored.
- Public key: `ota-server/keys/rltv-ota-signing.pub` and `system/configuration/ota-signing.pub`. The ISO copies the public key to `/etc/rltv/ota-signing.pub`.

Generate a new keypair only when you intend to rebuild the ISO. TVs already installed from another image keep the public key they shipped with.

```sh
cd ota-server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python cli/rltv_ota_cli.py keygen
cp keys/rltv-ota-signing.pub ../system/configuration/ota-signing.pub
```

## Run the server in Docker

Create the data directory as your user before the first start, then build and run the container:

```sh
cd ota-server
mkdir -p data/releases
docker compose up -d --build
```

Compose runs the container as UID 1000 so the bind-mounted `data/` directory stays writable. Check that the API is up:

```sh
curl -sS http://127.0.0.1:8765/api/v1/ota/health
```

`publicUrl` in that response must be `https://herbos.duckdns.org`. The TV uses that value when it downloads a package.

## HTTPS and DuckDNS

`herbos.duckdns.org` must resolve to this network’s public IP. Forward TCP 80 and 443 on the router to this machine, then put a certificate in front of the container. Let’s Encrypt HTTP-01 needs port 80 reachable from the internet.

Until HTTPS is working, a TV cannot use this server. The update client rejects plain HTTP.

## Point a TV at this server

1. Set `OTA_BASE_URL=https://herbos.duckdns.org` in `system/configuration/ota.conf`.
2. Copy the matching public key into `system/configuration/ota-signing.pub`.
3. Rebuild the ISO from this branch so a new install embeds that URL and key.
4. Reinstall the TV from that ISO. An older install keeps its original update server.

## Publish a release

Build the unsigned archive as described in the root README, then sign and publish it from `ota-server`:

```sh
export RLTV_OTA_PUBLIC_URL=https://herbos.duckdns.org
.venv/bin/python cli/rltv_ota_cli.py publish \
  ../dist/1.6.4/rltv-os-1.6.4-amd64.tar.gz \
  --version 1.6.4 \
  --channel stable \
  --min-version 1.5.0 \
  --name "HerbOS 1.6.4" \
  --notes-file ../docs/RELEASE-1.6.4.md
```

List, inspect, or roll back a channel with:

```sh
.venv/bin/python cli/rltv_ota_cli.py releases --channel stable
.venv/bin/python cli/rltv_ota_cli.py release-info 1.6.4 --channel stable
.venv/bin/python cli/rltv_ota_cli.py rollback 1.6.3 --channel stable
```

After publishing, check `https://herbos.duckdns.org/api/v1/ota/stable/manifest.json`. On a TV installed from this branch, open **Settings → Software Updates**, choose **Stable**, then download and install the release.
