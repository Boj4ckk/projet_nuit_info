#!/usr/bin/env bash
# Architecture gate: six frozen boundaries. Never edit to bypass a failure.
set -euo pipefail
cd "$(dirname "$0")/.."

failures=0

fail() {
    printf 'FAIL  %s\n' "$1" >&2
    failures=$((failures + 1))
}

pass() {
    printf 'ok    %s\n' "$1"
}

# 1. The domain imports no framework, I/O or network library.
if grep -RInE '^[[:space:]]*(from|import)[[:space:]]+(fastapi|starlette|pydantic|uvicorn|sqlite3|requests|httpx|openai|mcp|socket|urllib|http|pathlib|json)\b' app/domain; then
    fail "domain imports a framework, I/O or network module"
else
    pass "domain is framework-free"
fi
if grep -RInE '\bopen[[:space:]]*\(|\.read_text[[:space:]]*\(|\.write_text[[:space:]]*\(|\.read_bytes[[:space:]]*\(|\.write_bytes[[:space:]]*\(' app/domain; then
    fail "domain performs file I/O"
else
    pass "domain performs no file I/O"
fi

# 2. The domain never depends on adapters.
if grep -RInE '(app\.adapters|from[[:space:]]+\.\.adapters|from[[:space:]]+\.adapters)' app/domain; then
    fail "domain depends on adapters"
else
    pass "domain has no adapter dependency"
fi

# 3. The frontend directory contains no Python.
if [ -d web ] && find web -type f -name '*.py' -print -quit | grep -q .; then
    fail "web/ contains Python files"
else
    pass "web/ contains no Python"
fi

# 4. The frozen museum dataset is byte-for-byte intact.
if sha256sum -c scripts/museum.json.sha256 >/dev/null 2>&1; then
    pass "data/museum.json checksum matches"
else
    fail "data/museum.json was modified"
fi

# 5. No hardcoded secret in app/.
if grep -RInE '(sk-[A-Za-z0-9_-]{20,}|(api[_-]?key|password|secret)[[:space:]]*=[[:space:]]*"[^"]{4,}")' app; then
    fail "hardcoded secret detected in app/"
else
    pass "no hardcoded secret in app/"
fi

# 6. No HTML tag in the terminal rendering chain.
terminal_files=()
for candidate in app/adapters/render/text.py app/adapters/http/terminal.py; do
    if [ -f "$candidate" ]; then
        terminal_files+=("$candidate")
    fi
done
if [ "${#terminal_files[@]}" -gt 0 ] && grep -RInE '<[A-Za-z/][^>]*>' "${terminal_files[@]}"; then
    fail "HTML tag found in the terminal rendering chain"
else
    pass "terminal rendering chain is HTML-free"
fi

if [ "$failures" -ne 0 ]; then
    printf '\n%d architecture violation(s).\n' "$failures" >&2
    exit 1
fi

printf '\nArchitecture gate passed.\n'
