# API Contracts

`openapi.json` is generated from the FastAPI application and committed so the frontend can generate typed clients without running the API.

Regenerate from `backend`:

```powershell
python scripts/export_openapi.py
```

Regenerate frontend types from `frontend`:

```powershell
npm run api:generate
```

CI fails if either generated artifact is out of date.
