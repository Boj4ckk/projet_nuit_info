# Musee des Reussites de l'Humanite

Backend FastAPI du musee : API JSON, version terminal 80 colonnes, serveur MCP
et observabilite SQLite. Le frontend Three.js vit dans `web/` et n'est jamais
modifie par ce depot.

## Demarrage

```bash
uv venv
uv pip install -e ".[dev]"
cp .env.example .env
uvicorn app.main:app --reload
```

- API : `http://127.0.0.1:8000/api/museum`
- Terminal : `curl -sL http://127.0.0.1:8000/`
- Admin : `http://127.0.0.1:8000/admin/erreurs`

## Verification

```bash
bash scripts/check_architecture.sh && ruff check . && pytest
```
