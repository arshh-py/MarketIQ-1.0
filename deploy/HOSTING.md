# MarketIQ hosting preparation

MarketIQ requires a Python web process, a built Vue frontend, and persistent SQLite storage. The Dockerfile builds the frontend and serves it from the backend as one process. The image does not include `.env` files, local databases, or virtual environments.

## Environment variables

Configure these as runtime secrets/settings on the hosting provider, not in source control:

```text
DEMO_MODE=false
SERP_PROVIDER=scrapingdog
SCRAPINGDOG_API_KEY=<your key>
LLM_PROVIDER=scrapingdog
DATABASE_URL=sqlite:////data/marketiq.db
MARKETIQ_REQUIRE_AUTH=true
MARKETIQ_ACCESS_PASSWORD=<choose a strong demo password>
```

Mount persistent storage at `/data`. Use one web worker and one instance: the scheduler and SQLite are not designed for multiple independent instances. The server listens on the `PORT` provided by the host, or 5001 by default. Check `/api/health` after deployment.

For local Docker testing, first create an environment file outside the image containing the settings above, then:

```sh
docker build -t marketiq .
docker run --rm -p 5001:5001 --env-file backend/.env -e DATABASE_URL=sqlite:////data/marketiq.db -v marketiq-data:/data marketiq
```

The image has not been tested on Raspberry Pi hardware. Build and run on the laptop first, then test on the Pi before relying on scheduled collection.

## Public access

The optional shared-password gate protects the full app when `MARKETIQ_REQUIRE_AUTH=true` and requires username `marketiq` plus the configured password. If enabled without a password, requests fail closed. All judges share the same access and can trigger paid Scrapingdog requests or modify data; it is not a multi-user permissions system. Configure the password and API key only as runtime secrets, never in a repository, build argument, or chat. Use HTTPS for the gate.

Render free web services lose local files when restarted and can spin down, so they are unsuitable for durable SQLite history and five-hour automatic collection. A paid service with a persistent disk, or a suitable single-instance VPS, is required for this architecture. Actual Pi integration and remote synchronization are not implemented yet.
