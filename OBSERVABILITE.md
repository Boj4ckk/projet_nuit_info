# Observabilité

## Installation et configuration

Aucune dépendance supplémentaire : l'observabilité utilise SQLite et la
bibliothèque standard. Renseigner dans `.env` :

```dotenv
MUSEUM_DB_PATH=museum.db
ADMIN_USER=admin
ADMIN_PASSWORD=un-mot-de-passe-long
```

Puis démarrer :

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

La console est disponible sur `http://127.0.0.1:8000/admin/erreurs`, protégée
par Basic Auth avec `ADMIN_USER` / `ADMIN_PASSWORD`. Elle n'est jamais listée
dans les commandes publiques du terminal.

## Schéma `error_log`

| Colonne | Rôle |
|---|---|
| `id` | clé primaire |
| `ts` | UTC ISO 8601 avec millisecondes |
| `level` | `WARNING`, `ERROR`, `CRITICAL` |
| `component` | `http`, `api`, `terminal`, `mcp`, `domain`, `db`, `llm` |
| `operation` | action logique, par exemple `sqlite:insert_vote` |
| `message` | une ligne actionnable |
| `exc_type`, `exc_message` | classe et message de l'exception |
| `stacktrace` | traceback complet expurgé |
| `request_id` | corrélation avec `X-Request-Id` |
| `client_kind` | `curl`, `browser`, `mcp`, `internal` |
| `http_status`, `duration_ms` | contexte HTTP |
| `sql` | requête fautive, paramètres jamais inclus |
| `context` | JSON tronqué à 2 Ko et expurgé |
| `fingerprint` | hash de `exc_type` + sommet de pile normalisé |

Index sur `ts`, `component`, `level` et `fingerprint`. La rétention est de
7 jours ; `db.purge_errors()` est appelé au démarrage.

## Points d'instrumentation

| # | Point | Fichier et ligne |
|---|---|---|
| 1 | Exception applicative non rattrapée | `app/main.py:194` (`unhandled_error_handler`), écriture `app/main.py:196` |
| 2 | Échec de connexion SQLite | `app/adapters/db.py:94` (`_connect`), écriture `app/adapters/db.py:102` |
| 3 | Requête SQL en erreur | `app/adapters/db.py:132` (`execute`), rapport `app/adapters/db.py:147` et `app/adapters/db.py:247` |
| 4 | Erreur HTTP/API | middleware `app/main.py:116`, fonction `app/main.py:127`, écriture `app/main.py:144` |
| 5 | Appel LLM en échec + fallback | `app/adapters/llm/gardien_llm.py:95`, WARNING `app/adapters/llm/gardien_llm.py:96` |
| 6 | Dataset musée invalide au démarrage | `app/main.py:50` (`except MuseumDataError`), CRITICAL `app/main.py:51` |

Le point 4 classe automatiquement les `5xx` en `ERROR` et les `4xx` en
`WARNING`, avec `component=api` pour `/api`, `mcp` pour `/mcp`, `terminal`
pour un client texte et `http` sinon.

## Agrégation et corrélation

Le `fingerprint` est la clé de lecture de la console : la vue par défaut
regroupe les occurrences identiques et affiche le nombre, la première vue, la
dernière vue, le composant, le niveau et le message. Un clic sur l'empreinte
ouvre les occurrences détaillées. La recherche par `request_id` retrouve tous
les logs d'une requête, y compris ceux du renderer et de la base.

Chaque requête reçoit un `X-Request-Id`, propagé dans les logs et affiché en
pied des écrans terminal. Un visiteur peut donc transmettre cet identifiant
pour retrouver l'incident.

## Expurgation et rétention

`LLM_API_KEY`, `ADMIN_PASSWORD`, `Authorization`, les motifs de type
`sk-...` et les clés `api_key` / `password` / `secret` sont remplacés par
`[expurgé]`. Les réponses du gardien ne sont jamais stockées intégralement ;
seuls des compteurs et des longueurs entrent dans `context`. Les entrées de
plus de 7 jours sont purgées au démarrage.

## Console d'administration

- filtres : composant, niveau, date de début, date de fin, recherche plein
  texte, `request_id` ;
- vue groupée par empreinte, triée par dernière vue ;
- vue détaillée : traceback, SQL, contexte, statut HTTP, durée, request-id ;
- déclencheurs de démonstration : `/admin/boom?kind=sql|db|code|http|llm`.

Les déclencheurs produisent de vrais signaux : `sql` et `db` passent par le
wrapper SQLite, `code` par le gestionnaire global, `http` par le middleware et
`llm` par le chemin de fallback du gardien.

## Vérification locale

```bash
python -m pytest -q --cov --cov-report=xml:coverage-artifacts/python/coverage.xml
```

Parcours de démonstration :

1. ouvrir `/admin/erreurs` avec les identifiants admin ;
2. déclencher `/admin/boom?kind=llm`, puis `/admin/boom?kind=sql` ;
3. revenir à la console, filtrer sur `llm` ou `db` ;
4. cliquer sur l'empreinte puis sur une occurrence pour lire le traceback ;
5. rechercher le `request_id` renvoyé par la réponse en erreur.
