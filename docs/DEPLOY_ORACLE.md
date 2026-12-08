# Deploying on Oracle Cloud Always Free (ARM)

A guide, **not run yet**. It replaces the free Hugging Face Space, which is no longer free
for this app (checked 5 December 2026):

- Hugging Face's Spaces overview now says Gradio and Docker Spaces "require a paid plan to
  create" (PRO for a personal account). Free accounts keep static Spaces and up to 2 Gradio
  Spaces on ZeroGPU. Forum reports date the change to July 2026.
- The Streamlit SDK (`sdk: streamlit`, no Dockerfile) was retired on 30 April 2025 (Spaces
  changelog): Streamlit apps are created from a Docker template, so they are paid too. The
  app could not use it anyway: it runs the API in a second process beside the page, which
  only the Docker SDK allows.

## What the free tier gives

From Oracle's "Always Free Resources" page (5 December 2026):

| Resource | Always Free |
|---|---|
| Ampere A1 (`VM.Standard.A1.Flex`) | **2 OCPUs and 12 GB of memory** in all (down from 4 and 24 in mid-2026) |
| Block storage | 200 GB, boot volumes included (a boot volume is 50 GB by default) |
| Outbound data | 10 TB per month |

Two things to know before relying on it:

- **Idle reclamation.** Oracle may reclaim an Always Free instance that is idle for 7 days:
  95th-percentile CPU under 20%, network under 20%, and (A1 only) memory under 20%. A site
  with few visitors can match this. The API's resident memory (about 2 GiB of 12) is under
  20%. Watch for Oracle's warning email. Upgrading the account to Pay As You Go keeps the
  Always Free resources free and is the usual way out (it needs a card); check Oracle's
  terms first.
- **Capacity.** A1 instances are often "out of host capacity" in popular regions. Retry,
  or pick a less busy home region when creating the account (it cannot be changed later).

Expected speed: the 2-CPU figures in [DEPLOY.md](DEPLOY.md) ("local 2-CPU estimate"). An
A1 OCPU is one Ampere core without hyper-threading; its speed against the development machine's cores is
not measured.

## Will it build on ARM?

Yes, from the existing `uv.lock` (checked 5 December 2026): every locked package has a
`linux/aarch64` wheel or a source distribution, including `torch 2.15.0+cpu`
(`manylinux_2_28_aarch64`, from the CPU index) and `onnxruntime 1.32.0`
(`manylinux_2_28_aarch64`). `python:3.12-slim` is multi-arch. Build the image on the
instance itself (native ARM, no emulation).

The int8 reranker export (`data/models/onnx`) is built on first start, on the instance:
int8 kernels differ between x86 and ARM, so scores may move slightly. Check a few answers
(the probe below) before quoting the evaluation figures for the ARM host.

## 1. Create the instance

- Shape `VM.Standard.A1.Flex`, 2 OCPUs, 12 GB; image Ubuntu 24.04 (aarch64); boot volume
  50 GB (the image is about 3 GB, the models about 3.5 GB, the index a few hundred MB).
- Add your SSH key. Note the public IP.
- **Network (VCN security list or NSG):** ingress TCP 80 and 443 from `0.0.0.0/0` (80 for
  the certificate challenge and the redirect). Keep 22 open to your IP only if you can.
- **Host firewall:** Oracle's Ubuntu images ship `iptables` rules that reject everything
  but SSH. Open 80 and 443 before the reject rule:

  ```bash
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
  sudo netfilter-persistent save
  ```

  (Check the position with `sudo iptables -L INPUT --line-numbers`: the new rules must come
  before the `REJECT` line.)

## 2. Install Docker and get the code

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl git
curl -fsSL https://get.docker.com | sudo sh        # Docker Engine + the compose plugin
sudo usermod -aG docker "$USER" && newgrp docker
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile \
  && sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
sudo git clone https://github.com/<user>/morocco-legal-rag /opt/morocco-legal-rag
sudo chown -R "$USER" /opt/morocco-legal-rag && cd /opt/morocco-legal-rag
```

The swap file is a safety margin for the build and the first-start int8 export.

## 3. The index data

The index is built on a machine with the source PDFs, never on the instance. Either copy it:

```bash
# on the machine that ran `uv run mlrag index`
rsync -av data/index data/qdrant data/processed ubuntu@<ip>:/opt/morocco-legal-rag/data/
```

or fetch the archive published for the Space (`scripts/space/pack_data.py --upload`):

```bash
docker run --rm -v "$PWD/data:/app/data" -e HF_TOKEN morocco-legal-rag \
  python scripts/space/fetch_data.py <user>/<dataset> data      # after step 4's build
```

## 4. Settings and a compose override

`.env` (not committed; `chmod 600 .env`):

```bash
LLM_PROVIDER=...            # optional: an LLM for answers and Darija rewrites
LLM_BASE_URL=...            #   (see the provider table in README.md)
LLM_MODEL=...
LLM_API_KEY=...
SPACE_MODE=true             # fewer reranked chunks on 2 CPUs (see DEPLOY.md)
```

`docker-compose.oracle.yml`, next to `docker-compose.yml`:

```yaml
services:
  api:
    restart: unless-stopped
    ports: !override ["127.0.0.1:8010:8000"]   # only Caddy is public
    environment:
      SPACE_MODE: ${SPACE_MODE:-true}
      DEBUG_SEARCH: "false"
      TORCH_THREADS: "2"
      LATENCY_PROBE: ${LATENCY_PROBE:-}           # see step 7
  ui:
    restart: unless-stopped
    ports: !override ["127.0.0.1:8510:8501"]
```

The rate limit (10 questions per minute per IP) sees the `ui` container as the client, as
it sees the page process on a Space: it is shared by all visitors. Set
`RATE_LIMIT_PER_MINUTE` higher if that is too tight.

Build and warm up (the build takes a while on 2 cores):

```bash
docker compose -f docker-compose.yml -f docker-compose.oracle.yml build
docker compose -f docker-compose.yml -f docker-compose.oracle.yml run --rm api warmup
```

## 5. Start on boot (systemd)

`restart: unless-stopped` restarts a crashed container; a systemd unit brings the stack up
after a reboot and gives `systemctl` control. `/etc/systemd/system/mlrag.service`:

```ini
[Unit]
Description=morocco-legal-rag (docker compose)
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/morocco-legal-rag
ExecStart=/usr/bin/docker compose -f docker-compose.yml -f docker-compose.oracle.yml up -d
ExecStop=/usr/bin/docker compose -f docker-compose.yml -f docker-compose.oracle.yml down
TimeoutStartSec=900

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now mlrag
curl -s localhost:8010/ready      # 503 with the reason until the models are loaded
```

## 6. HTTPS with Caddy

Caddy on the host gets and renews a Let's Encrypt certificate by itself. It needs a DNS name
that points to the instance: a domain you control, or a free name such as
`<ip-with-dashes>.sslip.io`.

```bash
sudo apt-get install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt-get update && sudo apt-get install -y caddy
```

`/etc/caddy/Caddyfile`:

```
legal.example.org {
    encode gzip
    reverse_proxy 127.0.0.1:8510
}
```

```bash
sudo systemctl reload caddy
```

Caddy proxies Streamlit's WebSocket without extra settings. Only the page is public; the API
stays on `127.0.0.1`.

## 7. Check it

- `https://legal.example.org` shows the page; ask one French and one Darija question.
- Latency on this host: set `LATENCY_PROBE=1` in `.env`, `sudo systemctl restart mlrag`,
  then read `docker compose logs api` for the per-language summary; remove it again.
  (Compose reads `.env` to fill in `docker-compose.oracle.yml`; the containers only get
  the variables listed there and in `docker-compose.yml`.)
- Updates: `git pull`, rebuild, `sudo systemctl restart mlrag`.
