# 🐙 OctoConv DocParse Worker

<a name="octoconv-docparse"></a>Turn a PDF or scan into UTF-8 Markdown or structured JSON on a local CPU.
[Docling](https://github.com/docling-project/docling), Heron, TableFormer
and Tesseract extract text and tables in English and Russian.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/hero-mobile.svg">
    <img src="assets/readme/hero.svg" width="100%"
         alt="An inspection record in a PDF becomes Markdown or structured JSON with page references.">
  </picture>
</p>

[Quick start](#quick-start) · [Formats](#formats-and-options) · [Limits](#operational-limits) ·
[Worker setup](#enable-in-octoconv) · [Manifest](schema/manifest-docparse.json)

## Quick start

### Enable in OctoConv

**Run the worker** on a Linux host or VM with Landlock ABI 3 or newer and seccomp.
From the root of a fresh [OctoConv Standalone](https://github.com/tileforge/octoconv/blob/main/deploy/standalone/README.md) checkout, run

```sh
./octoconv install --profiles docparse --timeout 900
```

**Existing installation.** Changing profiles can restart Core. During a
maintenance window, stop new submissions, [pause active roles](https://github.com/tileforge/octoconv/blob/main/deploy/standalone/README.md#pause-for-maintenance)
and wait for running jobs to finish. Add `docparse` to `COMPOSE_PROFILES`
in `deploy/standalone/.env`, keeping the profiles already enabled.
From `deploy/standalone`, run `(unset COMPOSE_PROFILES && docker compose up -d --build)`
so the shell does not override the saved list. Check worker sessions
and resume only the roles you paused.

Allow 6 GiB of container memory. The installer provisions a separate
certificate, worker identity and manifest. The document quota and attempt
timeout apply.

To include the web workspace on a fresh installation with UI source access,
use `./octoconv install --profiles ui,docparse --timeout 900` instead.
Check the two PDF pairs in `GET /v1/capabilities`. See
[Standalone setup](https://github.com/tileforge/octoconv/tree/main/deploy/standalone) for details.

### Submit a PDF

**Extract Markdown.** Save a one-page inspection record as `drawing.pdf`.
Include the lines `Material steel` and `Quantity 120`. Run the request from
the directory containing the PDF.
Use Bash, curl 7.76+ and a [client key](https://github.com/tileforge/octoconv/blob/main/deploy/standalone/README.md#client-access).

```bash
# Use a trusted host. Before entering a key, check that Core owns the
# loopback port with docker compose ps core in deploy/standalone.
# Set API_PORT to the published port if it differs from 8090.
API="http://127.0.0.1:${API_PORT:-8090}"
read -rs -p 'OctoConv API key ' OCTOCONV_API_KEY
printf 'Authorization: ApiKey %s\n' "$OCTOCONV_API_KEY" |
  curl -q --noproxy 127.0.0.1 -sS --fail-with-body "$API/v1/jobs" -H @- \
  -F operation=convert -F target=md -F file=@drawing.pdf
```

Enter the `job_id` from the response to [check the job](https://github.com/tileforge/octoconv/blob/main/docs/API.md).

```bash
read -r -p 'Job ID ' JOB_ID
printf 'Authorization: ApiKey %s\n' "$OCTOCONV_API_KEY" |
  curl -q --noproxy 127.0.0.1 -sS --fail-with-body "$API/v1/jobs/$JOB_ID" -H @-
```

Repeat the status request while the job is `queued` or `active`. If it
fails, check `error_code`. When it is `done`, open `download_url` with the
[installation CA](https://github.com/tileforge/octoconv/blob/main/deploy/standalone/README.md#client-access).
Keep the signed link private and send the API key only to Core.

**Expected result** — Markdown with the material and quantity in reading order.
For a scanned page, check the recognized words and numbers against the PDF.

## Formats and options

Choose one target per job. Use `target=json` for the native DoclingDocument
export. In the [container test](tests/container.py), the block containing
`steel` has `prov[0].page_no` equal to `1`.

| Target | Type | Contents |
| --- | --- | --- |
| `md` | `text/markdown` | Headings, paragraphs and tables in reading order |
| `json` | `application/json` | Pages, document tree, text provenance and table cells |

In JSON, follow `body.children` references to read the document in order. A text block can carry `prov[].page_no` and `prov[].bbox` with the coordinate origin. Tables expose `data.table_cells` with row and column offsets and spans. Check the schema version when consuming native output. Some blocks may lack positional information. The internal source filename is always `source.pdf`.

To request an optional first-page preview, add `-F 'preview={"enabled":true,"format":"webp","sizes":[128,512]}'`. The conversion accepts empty options only. Preview delivery is best effort and remains off unless requested.

## Operational limits

- One job at a time, one PDF of at most 100 MiB and 64 pages. The maximum side is 3,600 PDF points and the area limit is 3,000,000 square points per page. Encrypted files are rejected.
- One primary artifact of at most 32 MiB or the lower assignment limit. An empty Markdown export or partial conversion fails the job.
- Standalone allocates a 6 GiB memory limit and 512 MiB temporary filesystem. Test local capacity before increasing concurrency. Each attempt starts a fresh parser process and reloads its models.
- Check high-impact fields against the original PDF. OCR can misread signs and units. Tables may shift values between cells. Treat all extracted text and markup as untrusted input.

## Isolation and models

The [Worker Protocol v2](https://github.com/tileforge/octoconv/blob/main/docs/WORKER-PROTOCOL.md) client connects to Core over mutual TLS,
sends heartbeats and renews its lease. It uses separate HTTPS contexts for
signed file transfers without shared storage credentials.

The parser runs in a private working directory with a minimal environment,
Linux Landlock ABI 3 or newer and a seccomp filter. Isolation failures abort
conversion. The parent stops the parser process group on cancellation or
deadline. Transfers have a total time limit and stop polling on cancellation.
Earlier uploads may remain in storage. Core records the final outcome.

On a limited private cgroup v2, the client monitors anonymous and shared memory and stops the parser near the limit to keep headroom for lease renewal. This best-effort check shares the container memory budget.

Image builds require network access to install dependencies and fetch the pinned [layout](models/docling-layout-heron.lock.json) and [table](models/docling-models.lock.json) files. The build checks each SHA-256 digest. The runtime uses the bundled files offline. Changing a snapshot requires updating its revision, checksums and licensing review. See the [Heron](https://huggingface.co/docling-project/docling-layout-heron) and [Docling Models](https://huggingface.co/docling-project/docling-models) model cards. MinerU is not bundled.

## Development

[![DocParse tests](https://github.com/tileforge/octoconv-worker-docparse/actions/workflows/ci.yml/badge.svg)](https://github.com/tileforge/octoconv-worker-docparse/actions/workflows/ci.yml)

```sh
mise run lint
mise run test
mise run build
sh tests/container.sh
```

The container test exercises scan OCR, JSON coordinates, Markdown, PNG and WebP covers, invalid input and the sandbox with networking disabled. It generates a test document in memory.

The transport and telemetry code were adapted from [OctoConv ImagePDF](https://github.com/tileforge/octoconv-worker-imagepdf/tree/eb7640de74ca771904dc6c04607693a1ed6b02eb). The pinned [protocol schema](schema/v1.schema.json) comes from OctoConv Core.

## License

This repository does not specify a project license.
