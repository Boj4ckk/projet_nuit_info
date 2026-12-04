# Musee des Reussites de l'Humanite

Backend FastAPI du musee : API JSON, version terminal 80 colonnes, serveur MCP
et observabilite SQLite. Le frontend vit dans `web/` et n'est jamais modifie
par ce depot.

## Demarrage

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

- API : `http://127.0.0.1:8000/api/museum`
- Terminal : `curl -sL http://127.0.0.1:8000/`
- MCP : `http://127.0.0.1:8000/mcp`
- Admin : `http://127.0.0.1:8000/admin/erreurs`

## Serveur MCP

Le serveur MCP utilise le transport **streamable HTTP** et expose les tools
`search_inventions`, `get_invention`, `vote_invention`,
`attempt_verification` et `get_registry`. Il est monte sur la meme application
que l'API et le terminal.

Configuration Claude Desktop avec `mcp-remote` :

```json
{
  "mcpServers": {
    "musee-reussites": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://127.0.0.1:8000/mcp"]
    }
  }
}
```

Configuration client acceptant directement le transport HTTP :

```json
{
  "mcpServers": {
    "musee-reussites": {
      "type": "streamable-http",
      "url": "http://127.0.0.1:8000/mcp"
    }
  }
}
```

## Verification

```bash
bash scripts/check_architecture.sh && ruff check . && pytest
```

L'usine lance elle-meme la couverture :

```bash
mkdir -p coverage-artifacts/python
python -m pytest -q --cov --cov-report=xml:coverage-artifacts/python/coverage.xml
```
