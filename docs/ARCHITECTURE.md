# GrantPilot AI — Architecture

Agentic funding-opportunity and compliance intelligence over the Horizon Europe 2026-2027 work
programme. Catalog evidence uses physical PDF pages. Model output can still misstate a fact.

## 1. Global architecture

```mermaid
flowchart LR
    subgraph Sources["Official PDFs (data/raw, git-ignored)"]
        GI[general_intro.pdf]
        GA[general_annexes.pdf]
        C5[cluster5.pdf]
    end

    subgraph Offline["Offline pipelines (CLI)"]
        ING["ingest<br/>PyMuPDF → LangChain splitter → MiniLM"]
        IMP["catalog import<br/>PyMuPDF tables + regex, verbatim evidence"]
    end

    Q[(Qdrant<br/>1,450 chunks, 384-d cosine)]
    S[(SQLite catalog<br/>4 topics + evidence quotes)]

    subgraph Backend["Python backend"]
        MCP["MCP server (stdio)<br/>6 read-only tools"]
        AG["LangGraph agent<br/>Groq chat model"]
        API["FastAPI<br/>catalogue, comparaison, conformité, /ask"]
    end

    UI["React + Vite frontend<br/>Dashboard · Explorer · Compare · Assistant"]

    Sources --> ING --> Q
    C5 --> IMP --> S
    S --> MCP
    Q --> MCP
    MCP <-->|tools/list, tools/call| AG
    S --> API
    Sources --> C["compliance.py<br/>règles et extraits vérifiés"]
    S --> C
    C --> API
    C --> MCP
    AG --> API
    API <-->|JSON over HTTP, /api| UI
```

| Layer | Module | Role |
|---|---|---|
| Ingestion | `documents.py`, `index.py` | Page-local chunks (≤ 220 MiniLM tokens), deterministic chunk IDs, Qdrant upsert |
| Retrieval | `index.search`, `hybrid.py` | Vector search; hybrid BM25 + vectors (RRF) with section context and entity filter |
| Catalog | `catalog/` | Structured topics; each value backed by a verbatim quote and its page (validated) |
| Tools | `mcp_server.py` | MCP server (official SDK v2): catalog tools + `search_documents` |
| Agent | `agent.py` | LangGraph model ↔ tools loop, evidence checks, confidence level |
| API | `api.py`, `serve.py` | FastAPI routes, CORS, single-process deployment serving the React build |
| UI | `frontend/` | React 19, TypeScript, Tailwind 4, React Router, Axios |
| Evaluation | `benchmark/`, `eval/` | 65 + 37 retrieval questions, 50 agent questions with overlap across tasks |

## 2. RAG pipeline

```mermaid
flowchart TB
    subgraph Ingest["Ingestion (python -m grantpilot ingest)"]
        P[PDF page text<br/>PyMuPDF, sorted] --> SP["RecursiveCharacterTextSplitter<br/>220 tokens, 32 overlap, page-local"]
        SP --> E["all-MiniLM-L6-v2 (CPU)<br/>normalized 384-d"]
        E --> QD[(Qdrant: text, source, page,<br/>chunk_id, start_index)]
    end

    subgraph Retrieve["Hybrid retrieval (hybrid.py)"]
        Qn[Question] --> V["Vector top-50<br/>(top-200 under entity filter)"]
        Qn --> L["BM25 over chunk text<br/>+ section IDs (topic / call)"]
        Qn --> F{"Names a topic<br/>or call ID?"}
        F -->|yes| R["Keep only that section's chunks"]
        F -->|no| N[All chunks]
        V --> RRF["Reciprocal Rank Fusion<br/>k = 60"]
        L --> RRF
        R --> RRF
        N --> RRF
        RRF --> G{"best cosine ≥ 0.25?"}
        G -->|yes| Out["Top-k passages<br/>document + page + verbatim text"]
        G -->|no| Empty["[] : no relevant passage"]
    end

    QD --> V
    QD --> L
```

Section context: a topic's detailed section starts with `<topic_id>: <title> Call:` and a call
overview with `<call_id> Overview of this call`. Each chunk is indexed lexically with the IDs of the
section it belongs to, so the boilerplate sentence "The total indicative budget for the topic is
EUR 15.75 million." is findable from its topic ID. Vectors are unchanged.

## 3. LangGraph agent

```mermaid
stateDiagram-v2
    [*] --> model: question (HumanMessage)
    model --> tools: tool_calls present
    model --> checks: final answer
    tools --> model: ToolMessage per call (JSON result or error)
    checks --> [*]: answer + sources + steps + confidence
    note right of model
        Groq chat model bound to the MCP tool schemas
        (system prompt: cite (topic_id, p. N) or (document, p. N))
    end note
    note right of checks
        Done in code, not by the LLM:
        Unicode hyphens and 【】 markers normalized,
        topic IDs not returned by tools flagged,
        cited pages checked against returned evidence,
        rule-based confidence (high / partial / insufficient)
    end note
```

- State: LangGraph `MessagesState`; routing with the prebuilt `tools_condition`; at most 12 steps.
- The `tools` node calls the **real MCP client** for each tool call (no direct catalog access).
- Sources are extracted by code from tool results, never from the model's text.
- Steps exposed to the UI are actions only (tool, arguments, result summary, checks): no chain of thought.
- Confidence: *insufficient* without any tool source; *partial* when a tool failed, no page is cited,
  a cited page is outside the returned evidence, or a topic ID was not returned; otherwise *high*.
  It is a rule, not a probability.

## 4. MCP architecture and tools

```mermaid
sequenceDiagram
    participant API as FastAPI /ask
    participant AG as LangGraph agent
    participant CL as MCP client
    participant SV as MCP server (subprocess)
    participant DB as SQLite / Qdrant
    API->>AG: question
    AG->>CL: tools/list (once)
    CL->>SV: initialize + tools/list
    SV-->>CL: 6 tool schemas (JSON Schema)
    AG->>CL: tools/call(name, args)
    CL->>SV: JSON-RPC over stdio
    SV->>DB: parameterized SQL / hybrid search
    DB-->>SV: rows / passages
    SV-->>CL: structured result or is_error
    CL-->>AG: ToolMessage
    AG-->>API: answer, sources, steps, confidence
```

| Tool | Parameters (validated) | Returns | Backed by |
|---|---|---|---|
| `search_funding_calls` | `keyword`, `programme`, `domain`, `action_type` (≤ 200 chars, substring), `deadline_from`, `deadline_to` (ISO dates) — all optional | Topics with main fields, `source_pages`, `field_pages` (page of each field's evidence) | SQLite, parameterized `instr()` filters |
| `get_funding_call` | `topic_id` (required) | Full record: requirements, `evidence_quotes` (field, page, verbatim quote) | SQLite; a call ID returns an error naming the call's topics |
| `compare_funding_calls` | `topic_ids` (list, ≥ 2) | `field → {topic_id: value}` and `field_pages` per topic | SQLite |
| `check_eligibility` | Topic ID, stated profile fields | Indicative criteria, unknowns and verified quotes | SQLite and PDFs |
| `list_required_documents` | Topic ID | Documents, stages and evidence | SQLite and PDFs |
| `search_documents` | `query` (3-500 chars), `top_k` (1-50, capped at 8) | Verbatim passages: document, page, chunk_id, text; `[]` below the cosine gate | Qdrant + BM25 (hybrid), lazily loaded |

Security properties: every tool is read-only; the model never writes SQL (values are bound
parameters, column names are constants); arguments are validated by Pydantic before execution;
anticipated failures return an MCP `is_error` result with a clear message, unexpected ones are masked.

## 5. API and deployment

| Route | Purpose | Errors |
|---|---|---|
| `GET /health` | Service, catalog and MCP session status (`starting`, `ready` after warm-up, `degraded (document search)`, `error (Type)`) | — |
| `GET /calls` | Search with filters | 422 invalid parameters, 503 catalog missing |
| `GET /calls/{topic_id}` | Full record with evidence | 404 (message names a call's topics) |
| `POST /calls/compare` | 2-10 topics side by side | 400 duplicate, 404 unknown, 422 |
| `GET /eligibility/countries`, `GET /calls/{topic_id}/documents`, `POST /calls/{topic_id}/eligibility` | Evidence-based checks | 404 unknown topic, 422 invalid profile |
| `POST /ask` | Agent answer, tools, sources, citations, steps, confidence | 503 no Groq key or MCP server not startable, 502 agent/MCP/Groq failure (type only) |

**Persistent MCP session.** The API opens **one** MCP server subprocess at startup (FastAPI `lifespan`)
and shares it across `/ask` requests (`mcp_client.PersistentSession`). A dedicated task owns the client
(anyio requires enter/exit in the same task); requests only send JSON-RPC calls, which MCP multiplexes.
Right after opening, a warm-up `search_documents` call loads MiniLM and builds the BM25 index once
(about 20-30 s, in the background: catalog routes are served meanwhile). A tool error does not close the
session; if the subprocess dies, the next request reopens it; shutdown closes it. In the server, a lock
makes concurrent first searches (tools run in worker threads) load the model only once.
`/calls` and `/calls/compare` keep reading SQLite directly (a few ms; MCP would only add a hop).
Measured on this machine, outside Groq generation: `/ask` ≈ 16-28 s per question with a subprocess per
question, ≈ 0.12 s with the persistent session (`eval/results/perf/`, script `eval/perf_mcp_session.py`).

- Development: `python -m grantpilot.api` + `npm run dev` (Vite proxies `/api`).
- Single process: `python -m grantpilot.serve` serves the React build on `/` and the API on `/api`.
- CORS: explicit origins (`GRANTPILOT_CORS_ORIGINS`), no credentials.

## 6. Contrôles de la version de soutenance

Le pipeline RAG de la CLI (`rag.py`) contrôle les identifiants de passages. L’agent
(`agent.py`) construit séparément les sources à partir des résultats MCP. Le graphe
alterne modèle et outils. Après la sortie du graphe, `run_agent` vérifie les références,
les plages inclusives et certains chiffres ou extraits en regard du PDF. Les contrôles
ne démontrent pas l’équivalence sémantique de chaque phrase. Une page isolée sans
référence exploitable ne suffit plus. Une plage inversée ou de plus de 100 pages est signalée.

Le serveur conserve sa limite de huit passages par recherche. Pour chaque question,
le nœud outils sérialise en JSON compact et retranche la longueur de chaque résultat
d’une enveloppe indicative de 5 600 caractères. Il écarte les UUID déjà communiqués
et garde les premiers passages entiers dans l’ordre du classement, dont au moins le
premier inédit par recherche. Une fiche structurée reste entière. Les sources de l’agent
ne contiennent que les éléments transmis. Les traces brutes MCP restent indépendantes.
Le contrôle en tokens du script de campagne reste déterminant et peut encore refuser
une requête. Il ne s’applique pas automatiquement à la route API.

Les règles de conformité utilisent les listes des annexes, les exceptions du topic
et des citations revérifiées sur disque. Une condition sans preuve vérifiée reste
indéterminée. Un échec explicite prime sur l’inconnu. Les critères non applicables
sont exclus. Aucun statut n’établit une éligibilité officielle. Le formulaire appelle
directement ces règles. La voie conversationnelle filtre aussi les faits proposés
par le modèle. Les expressions anglaises reconnues sont limitées, surtout pour les
booléens. Pour les autres formulations, préférer les champs structurés.

Le mode de démonstration désactive dotenv dans le parent et le processus MCP.
Le client de rejeu injecte les tours archivés de dat-06 dans le même graphe en
exécutant la fiche sur le catalogue local. Aucun modèle distant n’est initialisé.
