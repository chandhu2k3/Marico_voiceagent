# Frontend

Next.js App Router frontend for the MARICO Intelligent Sales OS.

## Current scope

- Application shell and safe-default status page.
- Typed API client generated from `contracts/openapi.json`.
- Backend liveness check in the browser.
- No fabricated dashboard metrics.
- Authentication UI is not implemented yet; Phase 2 authentication is API-only.

## Setup

```powershell
cd frontend
npm install
npm run api:generate
Copy-Item .env.example .env.local
npm run dev
```

Open <http://127.0.0.1:3000>.

## Checks

```powershell
npm run lint
npm run typecheck
npm run build
```
