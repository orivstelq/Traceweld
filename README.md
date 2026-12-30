# Traceweld 0.1.1

Explore 18 fictional checkout incidents on your own machine. Follow a request
through a delay, inspect the receipts behind a finding and export a replay as JSON.

> Traceweld is an independently developed software engineering workbench for synthetic incident investigations. Reported diagnostic results come from synthetic engineering development fixtures with recurring templates. Independent scientific and diagnostic research qualification remains pending. The experimental lightweight ML filter showed no improvement in final diagnostic accuracy over the deterministic path in this comparison. The operational diagnostic worker is outside this release.

## Run the prebuilt workstation

Tested on Apple silicon macOS with CPython 3.12 and uv. Download all nine
individually uploaded assets from the v0.1.1 release into one empty directory.
Skip GitHub's two automatic source archives. Compare the first command's output
with the SHA-256 for SHA256SUMS on the project website before running any code.
Stop on any mismatch. Substitute the verified 64-digit value for PIN.

```sh
shasum -a 256 SHA256SUMS
shasum -a 256 -c SHA256SUMS
unzip traceweld-0.1.1-workbench.zip
export UV_PROJECT_ENVIRONMENT="$PWD/.env-runtime"
uv sync --project traceweld-0.1.1 --no-dev --frozen
.env-runtime/bin/python -I -B launch.py PIN traceweld-0.1.1
```

The dependency installation needs package access or a populated cache. Use
`--offline` with uv for a cached install. Keep the trusted interpreter and
environment outside the extraction. Checksums check file integrity and do
not authenticate a publisher. No API key, database or Node runtime is needed
for the prebuilt app. Visit http://127.0.0.1:4172/ and stop with Control-C.

## Inspect a replay

1. Select **Parallel operations**. Follow each finding to distinct witnesses.
   Compare elapsed time with the sum of spans that overlap.
2. Compare **Two bursts** with **Later symptom**. Inspect the recovery interval
   and check whether any symptoms remain unexplained.
3. Open **Competing delays**. Inspect the alternatives that prevent attribution.
   Export stores the active synthetic replay locally.

The simulator produces typed spans and receipts. Measurements and episode
boundaries feed phase rules by default. The optional learned filter changes
proposal selection. A deterministic software verifier checks repeated witnesses,
continuity, blocking relationships and residual symptoms without relying on
the ranker's score. This check cannot supply independent human judgment.

## Build from source

Extract the source ZIP into a separate directory or use the release tag.
From its root, use CPython 3.12, uv, Node 26.15.0 and pnpm 11.25.0.
For populated caches, add `--offline` to both install commands.

```sh
unset NEXT_PUBLIC_BASE_PATH OPENAI_API_KEY UV_PROJECT_ENVIRONMENT
uv sync --no-dev --frozen
export NEXT_TELEMETRY_DISABLED=1
export TW_BUILD_REVISION="$(cat REVISION)"
(cd apps/web && pnpm install --frozen-lockfile --ignore-scripts && pnpm build)
.venv/bin/python -B -m traceweld.workbench
```

REVISION is the web input identifier. It consists of the first 40 hex digits
of SHA-256 over the sorted web input checksums, using UTF-8 lines of lowercase
SHA-256, two spaces, repository-relative POSIX path and LF. Use the release tag
for Git provenance. The web lock also covers tools shared with a larger console.
The runtime archive serves only the investigation route and its dependencies.

See NOTES.md for scope, LICENSE for Apache-2.0 and NOTICE for exceptions.
Keep the notices directory with each distribution.
