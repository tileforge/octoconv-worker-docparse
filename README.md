# OctoConv DocParse

[![DocParse tests](https://github.com/tileforge/octoconv-worker-docparse/actions/workflows/ci.yml/badge.svg)](https://github.com/tileforge/octoconv-worker-docparse/actions/workflows/ci.yml)

Convert PDF files, including scans, to UTF-8 Markdown or structured JSON on a local CPU. This optional worker uses [Docling](https://github.com/docling-project/docling), Heron, TableFormer and Tesseract with Russian and English recognition.

[Standalone setup](https://github.com/tileforge/octoconv/tree/main/deploy/standalone) · [Worker Protocol v2](https://github.com/tileforge/octoconv/blob/main/docs/WORKER-PROTOCOL.md) · [Manifest](schema/manifest-docparse.json)

## Enable in OctoConv

Use a Core revision with the `docparse` profile. In a **fresh** dedicated Core checkout run

```sh
./octoconv install --profiles ui,docparse --timeout 900
```

For an existing installation add `docparse` to the enabled profiles while preserving its existing settings and volumes. The installer provisions a separate certificate, worker identity and manifest. Verify the two PDF pairs in `GET /v1/capabilities`. The document quota and attempt timeout apply.

## Submit a PDF

Set `API_KEY` to your client key. Choose one target per job.

```sh
curl --fail-with-body -H "Authorization: ApiKey $API_KEY" \
  -F file=@drawing.pdf -F operation=convert -F target=md \
  http://127.0.0.1:8090/v1/jobs
```

Use `target=json` for the native DoclingDocument export. Poll `GET /v1/jobs/{id}` and download the completed artifact using its temporary URL. Keep the client key on API calls only.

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

The client dials Core over mutual TLS, sends heartbeats, renews its lease and uses separate HTTPS contexts for signed file transfers. It does not need shared storage credentials. The parser runs with a minimal environment, a private working directory, Linux Landlock ABI 3 or newer and a seccomp filter. Isolation failures abort conversion. The parent terminates the parser process group on cancellation or deadline. Transfers use a total time limit and stop polling on cancellation. Previously uploaded objects can still exist. Core records the final outcome. On a limited private cgroup v2, the client monitors anonymous and shared memory and stops the parser near the limit to keep headroom for lease renewal. This best-effort check shares the container memory budget.

Image builds require network access to install dependencies and fetch the pinned [layout](models/docling-layout-heron.lock.json) and [table](models/docling-models.lock.json) files. The build checks each SHA-256 digest. The runtime uses the bundled files offline. Changing a snapshot requires updating its revision, checksums and licensing review. See the [Heron](https://huggingface.co/docling-project/docling-layout-heron) and [Docling Models](https://huggingface.co/docling-project/docling-models) model cards. MinerU is not bundled.

## Development

```sh
mise run lint
mise run test
mise run build
sh tests/container.sh
```

The container test exercises scan OCR, JSON coordinates, Markdown, PNG and WebP covers, invalid input and the sandbox with networking disabled. It generates a test document in memory.

The transport and telemetry code were adapted from [OctoConv ImagePDF](https://github.com/tileforge/octoconv-worker-imagepdf/tree/eb7640de74ca771904dc6c04607693a1ed6b02eb). The pinned [protocol schema](schema/v1.schema.json) comes from OctoConv Core.
