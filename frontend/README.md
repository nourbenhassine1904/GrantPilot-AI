# GrantPilot AI — frontend

React 19 + TypeScript + Vite, Tailwind CSS 4, React Router, Axios, Lucide React.

```powershell
cd frontend
npm install
npm run dev      # http://localhost:5173 (start the API first: python -m grantpilot.api)
npm run build    # type-check (tsc -b) + production build in dist/
npm run lint     # oxlint
```

## API access

- `src/config.ts` centralises the API URL. Default `/api`: in development the Vite proxy
  (`vite.config.ts`) forwards `/api/*` to FastAPI (`VITE_API_PROXY_TARGET`, default
  `http://127.0.0.1:8000`), so the backend needs no CORS. See `.env.example`.
- `src/services/api.ts`: shared Axios client and thin typed wrappers for `/health`, `/calls`,
  `/calls/{topic_id}`, `/calls/compare`, `/ask`. Business logic stays in the backend.
- `src/types/api.ts`: TypeScript shapes of the API responses.

## Structure

```
src/
  components/   reusable UI (Sidebar, TopBar, cards, navigation config)
  layouts/      AppLayout (sidebar + top bar + routed content)
  pages/        Dashboard, module placeholders, 404
  services/     Axios client
  types/        API types
  hooks/        useApiHealth (real GET /health status)
  assets/       logo
```

## Screens

- **Dashboard**: live catalog figures (topics, next deadline, documents) and shortcuts.
- **Funding Explorer** (`/explorer`): filters kept in the URL, topic cards with per-field page badges,
  selection for comparison; topic page (`/explorer/:topicId`) with key facts, requirements and verbatim quotes.
- **Compare Opportunities** (`/compare?ids=a,b`): side-by-side table, each value with its evidence page.
- **AI Assistant** (`/assistant`, loaded on demand): Markdown answer, tool calls, sources from tool results,
  agent warnings. Each question runs the agent (Groq), so it can take up to a minute.

For production, `python -m grantpilot.serve` (repository root) serves `dist/` and the API under `/api`
from one process; otherwise put `dist/` behind a reverse proxy mapping `/api` to FastAPI, or enable CORS.
