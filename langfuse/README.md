# Langfuse (local Docker)

This directory runs a **self-hosted [Langfuse](https://langfuse.com)** stack so you can capture traces, scores, and prompts during development.

**Prompts:** git files under [`../prompts/`](../prompts/) are the source of truth. After Langfuse is up and API keys are in the repo root `.env`, sync prompts:

```bash
tadvisor prompts sync
```

Set `PROMPT_SOURCE=langfuse` or `auto` in `.env` to fetch the `production` label at runtime. See [`../prompts/README.md`](../prompts/README.md).

## What runs here

Langfuse **v3** is split across several processes and data stores. A “web + Postgres only” setup is not supported upstream; this compose file matches the **minimal official layout**:

| Service | Role |
|--------|------|
| **langfuse-web** | Web UI and HTTP API (what you open in the browser). |
| **langfuse-worker** | Background ingestion and processing. |
| **postgres** | Relational data (orgs, projects, users, API key metadata, etc.). |
| **clickhouse** | High-volume trace and event analytics. |
| **redis** | Queues and coordination between web and worker. |
| **minio** | S3-compatible object storage for media exports and related blobs. |

Data is stored in **named Docker volumes** so it survives container restarts unless you remove those volumes on purpose.

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Compose v2 (e.g. `docker compose version`).
- Enough disk and RAM for Postgres, ClickHouse, and MinIO (a few GB free disk is reasonable for local dev).

## Setup steps

1. **Go to this directory**

   ```bash
   cd langfuse
   ```

2. **Create your local env file**

   ```bash
   cp .env.example .env
   ```

3. **Set secrets in `.env`**

   At minimum, replace placeholder values for production-like safety. For local-only experimentation you can start with the examples, but you should still set strong values before any shared or sensitive use.

   - **`NEXTAUTH_SECRET`** — session signing for the web app. Example:

     ```bash
     openssl rand -base64 32
     ```

   - **`ENCRYPTION_KEY`** — exactly **64 hex characters** (32 bytes). Example:

     ```bash
     openssl rand -hex 32
     ```

   - **`SALT`** — arbitrary long random string used with encryption; pick something unique.

   Align **`DATABASE_URL`** with **`POSTGRES_USER`**, **`POSTGRES_PASSWORD`**, and **`POSTGRES_DB`** if you change Postgres credentials. The default URL in `.env.example` matches the default Postgres service in `docker-compose.yml`.

   Keep **`NEXTAUTH_URL`** as `http://localhost:3000` unless you access the UI through another host or port (then update it to match how you open the app).

4. **Start the stack**

   ```bash
   docker compose up -d
   ```

   First boot can take a few minutes while images download and migrations run.

5. **Open the UI**

   In a browser, go to **http://localhost:3000**. Complete sign-up for the first admin user, then create an organization and project if the UI prompts you.

6. **Get API keys for later SDK use**

   In the Langfuse UI, open your project **Settings** and create or copy the **public** and **secret** keys. You will point the Langfuse client at `http://localhost:3000` (or your chosen base URL) and use those keys when you integrate the SDK.

## Ports (defaults)

| Port | Service | Notes |
|------|---------|--------|
| **3000** | langfuse-web | Main UI and API from the host. |
| **3030** | langfuse-worker | Bound to **127.0.0.1** only. |
| **5432** | postgres | **127.0.0.1** only. |
| **6379** | redis | **127.0.0.1** only. |
| **8123**, **9000** | clickhouse | **127.0.0.1** only. |
| **9090** | minio API | Host maps to MinIO port 9000 in the container. |
| **9091** | minio console | **127.0.0.1** only. |

If something else on your machine already uses one of these ports, change the **left-hand** side of the `ports:` mapping in `docker-compose.yml` for the conflicting service.

## Useful commands

```bash
# Follow logs
docker compose logs -f

# Stop containers (keeps volumes / data)
docker compose down

# Stop and delete named volumes (wipes local Langfuse data)
docker compose down -v
```

## Troubleshooting

- **ClickHouse unhealthy / exit 137 / restart loop (Colima)** — Check `docker inspect langfuse-clickhouse-1 --format '{{.State.OOMKilled}}'`. If `true`, the Docker VM ran out of RAM. Colima defaults to **2GiB**, which is too small for Postgres + ClickHouse + Redis + MinIO + Langfuse. Give the VM more memory, then bring the stack back up:

  ```bash
  colima stop
  colima start --memory 8 --cpu 4
  cd langfuse && docker compose up -d
  ```

  ClickHouse logs may also warn `Available memory at server startup is too low (2GiB)` before it is killed.

- **Containers stay unhealthy** — Run `docker compose ps` and `docker compose logs <service>` for the failing service. ClickHouse and Postgres often need a short warm-up on first start.
- **Cannot sign in / session errors** — Confirm `NEXTAUTH_URL` matches the URL you use in the browser (scheme, host, and port).
- **SDK cannot reach Langfuse** — From code running on the host, the API base URL is usually `http://localhost:3000`. From code running *inside another Docker container*, use the hostname `langfuse-web` and port `3000` on the Docker network, or publish the web port and use `host.docker.internal` where supported.
- **Tadvisor runs but the Langfuse UI stays empty** — Put `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and `LANGFUSE_BASE_URL` in the **tadvisor repository root** `.env` (the same file as `OPENAI_API_KEY`), not only in `langfuse/.env`. Ensure `LANGFUSE_TRACING_ENABLED` is not set to `false` in your shell or `.env`. Run with `LOG_LEVEL=DEBUG` or `LANGFUSE_DEBUG=true` to see exporter diagnostics.
- admin@admin.com/Admin$123

## Further reading

- [Langfuse self-hosting](https://langfuse.com/docs/deployment/self-host)
- [Configuration (environment variables)](https://langfuse.com/docs/deployment/self-host#configuration)
