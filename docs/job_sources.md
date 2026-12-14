# Job source policy

The scout uses documented API endpoints only. It does not scrape HTML pages or
bypass robots, authentication, rate limits, or provider controls.

## Routing rules

- Adzuna is used when `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` are configured.
- Arbeitnow is always eligible for a live search and requires no key.
- Remotive is called only when the approved hiring request has `work_mode=remote`.
- Providers run concurrently with independent timeouts.
- A provider error produces a partial result; it does not discard successful sources.
- Results are normalized and deduplicated before analysis.
- Source names are retained in normalized records for provenance.

## Provider requirements

- Adzuna: keep attribution and comply with the account's usage terms.
- Arbeitnow: keep a link back when displaying its jobs.
- Remotive: use its public feed conservatively and link back to the original job.

- Jooble is attempted when configured; a provider-side 403 is isolated and does not crash the run.
- USAJOBS is enabled for US searches when its API key and user-agent are configured.
- The live UI permits up to three bounded attempts by default. Each attempt expands the query/location plan when the target count is not met; results are deduplicated before analysis.
- A local Adzuna quota guard tracks attempted calls per credential fingerprint, without storing the secret. Rotating credentials starts a separate local budget; Adzuna's own account limits still apply. Pre-migration hits remain as legacy audit records and are not assigned to the new credential.

## Optional infrastructure

Start Prometheus, Grafana, and the local OTLP collector with:

```text
docker compose --profile observability up -d
```

Then open Prometheus at `http://127.0.0.1:9090` and Grafana at
`http://127.0.0.1:3000`. Add a Grafana Prometheus data source using the Docker
service URL `http://prometheus:9090`. The app scrape endpoint is
`/metrics/prometheus`. The collector currently logs received traces locally;
Langfuse remains the production trace backend.
