#!/bin/bash
# From the reviewed checkout, with populated caches, pinned tools and browsers.
set -eu
unset UV_PROJECT_ENVIRONMENT NEXT_PUBLIC_BASE_PATH NEXT_PUBLIC_TW_RECORDINGS OPENAI_API_KEY
export NEXT_TELEMETRY_DISABLED=1 TW_BUILD_REVISION="$(cat REVISION)"
result=${1:?fresh evidence path}
prior=${2:?folder of the nine original v0.1.1 assets}
mkdir "$result"
out=$(cd "$result" && pwd -P)
py="$PWD/.venv/bin/python"
fail=0
stage(){
  local name=$1
  shift
  if "$@" >"$out/$name.log" 2>&1; then
    echo "PASS $name" | tee -a "$out/checks.txt"
  else
    echo "FAIL $name" | tee -a "$out/checks.txt"
    fail=1
  fi
}
stage install uv sync --offline --frozen
stage lock uv lock --offline --check
stage python "$py" -m pytest -vv -ra
stage lint uvx --offline ruff@0.17.8 check scripts tests traceweld launch.py
stage format uvx --offline ruff@0.17.8 format --check --line-length 106 scripts tests traceweld launch.py
stage types "${MYPY:-mypy}" --python-executable "$py" traceweld
stage examples sh tests/examples.sh "$out"
stage comparison env PYTHONPATH=. "$py" tests/comparison.py "$out/comparison"
stage challenge env PYTHONPATH=. "$py" tests/adjudicated.py "$out/panel"
stage web bash -ec 'cd apps/web; pnpm install --offline --frozen-lockfile --ignore-scripts; pnpm typecheck; pnpm lint; pnpm test --reporter=verbose; pnpm build'
stage startup node tests/browser.mjs "$out"
stage matrix node tests/matrix.mjs "$out"
stage interaction node tests/extended.mjs "$out"
if test -f website/index.html; then
 stage preview "$py" scripts/preview.py "$out/public"
 "$py" -m http.server 4189 --bind 127.0.0.1 --directory "$out/public" >"$out/http.log" 2>&1 &
 pid=$!
 trap 'kill "$pid" 2>/dev/null || true' EXIT
 sleep 1
 if kill -0 "$pid"; then
   stage parity node tests/preview.mjs http://127.0.0.1:4189/traceweld/ "$out" "$out/public"
   kill "$pid"
 else
   echo 'FAIL preview port' | tee -a "$out/checks.txt"
   fail=1
 fi
 trap - EXIT
else
 echo 'NOT APPLICABLE separate website requires public checkout' | tee -a "$out/checks.txt"
fi
stage distribution "$py" -u scripts/qualify.py "$out/delivery" --previous "$prior"
exit "$fail"
