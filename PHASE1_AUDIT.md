# Phase 1 — Recovery baseline audit

**Repository:** `datameister66/strategy-agent`  
**Baseline branch:** `main`  
**Working branch:** `recovery/provider-independent`  
**Baseline project instructions:** `instructions.txt`, v0.10.12 (DRAFT), dated 2026-12-27.

## Executive finding

The repository contains a substantial, modular Streamlit application. The recovery should preserve the existing application and replace only the provider-dependent boundary. The current provider work on this branch is a prototype, not a deployable release. No production deployment or merge to `main` has been performed.

## Baseline architecture

| Component | Responsibility |
|---|---|
| `app.py` | Streamlit interface, staff orchestration, conversation state, tool dispatch, session logging |
| `instructions.txt` | Product behavior, staff roles, methods, source standards, output requirements and acceptance criteria |
| `chunks.json` | Local doctrine/reference corpus |
| `app.py::search_doctrine` | BM25 retrieval over the local corpus and session uploads |
| `userdocs.py` | Session-only PDF, Word and text document ingestion |
| `mapfinder.py` | Historical-map search, preview and license checks |
| `exhibits.py` | Structured exhibit parsing and rendering |
| `staffview.py` | Staff answer presentation and live rendering |
| `export.py` | Word and PowerPoint exports |
| `appcheck.py` | Draft checks for unverified claims and unsupported attributed quotations |
| `branding.py` | Sand Table identity and visual system |
| `intent.py` | Commander's/Leadership's Intent entry workflow |
| `add_to_library.py` | Build/update the searchable corpus from source documents |

The working tree retains the original doctrine corpus, instruction file, map assets, exhibit, export, staff-view, upload, branding, intent, and library-building modules. The branch comparison reports changes only to `.gitignore`, `app.py`, `requirements.txt`, and the new `providers.py`.

## Original provider coupling

The baseline `main` branch imports the Anthropic SDK in `app.py`, initializes an Anthropic client using `ANTHROPIC_API_KEY`, selects the model `claude-sonnet-5-5`, streams through the Messages API, and declares Anthropic's server-side web-search tool. Local doctrine and map tools are application-managed.

## Current recovery-branch changes

- `.gitignore`: adds exclusions for local `.env` files, Streamlit secrets, and Python bytecode.
- `requirements.txt`: replaces the Anthropic package with the OpenAI package.
- `app.py`: routes setup and streaming through a new provider boundary and uses configuration values for provider/model.
- `providers.py`: preliminary OpenAI Responses API adapter translating conversation messages, local function tools, web search, stream events, citations, and usage.

The provider adapter has received two narrow hardening changes: it passes the original web-search blocked-domain list into the Responses web-search tool, and it explicitly handles failed/incomplete responses. These changes are code-reviewed only, not runtime-verified.

## Findings and risks to resolve before deployment

1. **Provider adapter is not yet accepted.** Its stream-event mapping, tool-call round trips, image-bearing map previews, citations, multi-turn history, interruption handling, and usage reporting need executable tests against the installed OpenAI SDK.
2. **Model default is not approved.** Select a currently supported model after checking the account/API availability and testing output quality. Do not treat the current default as validated.
3. **Web search is not behaviorally equivalent until tested.** Verify that blocked domains are enforced by the API, that citations are captured and rendered correctly, and that the original source-quality instructions remain effective.
4. **Cache behavior changed.** Anthropic prompt-cache metadata is no longer meaningful to the OpenAI adapter. Confirm that the app does not misreport caching or rely on Anthropic-only history semantics.
5. **Conversation compaction needs regression tests.** It currently manipulates provider-shaped message blocks and was written for the original Messages API representation.
6. **Runtime/deployment configuration is not yet validated.** Confirm Community Cloud Python version, dependency resolution, Secrets names, app entry point, and any existing deployment settings before release.
7. **Logging/privacy needs review.** The optional GitHub log upload uses a personal access token and writes session transcripts to a separate repository. Confirm scope, destination privacy, retention, and user notice.
8. **No baseline automated test suite or CI workflow was present in the inspected repository tree.** A test plan is required before changing production.

## Configuration inventory from the baseline code

| Setting | Purpose | Required? |
|---|---|---|
| `ANTHROPIC_API_KEY` | Original model provider credential | Required on original deployment |
| `APP_PASSWORD` | Optional app access gate | Optional |
| `GITHUB_TOKEN` | Optional GitHub session-log upload | Optional |
| `LOG_REPO` | Destination repository for session logs | Required only when log upload is enabled |

The recovery branch introduces `AI_PROVIDER`, `OPENAI_MODEL`, and `OPENAI_API_KEY` for the replacement provider. The old Community Cloud Secrets must not be deleted until the replacement is tested and the production cutover is approved.

## Phase 1 verification status

| Check | Status |
|---|---|
| Recovery branch created from `main` | Pass |
| `main` left untouched | Pass |
| Baseline project instructions identified | Pass |
| Original modules and data retained in branch tree | Pass |
| Provider-specific coupling located | Pass |
| Secret-file exclusions added | Pass |
| Provider adapter reviewed for obvious gaps | In progress |
| Python dependency installation and syntax checks | Not run in a matching local environment |
| Automated regression tests | Not yet established |
| Streamlit Community Cloud smoke test | Not run |
| Production deployment | Not attempted |

## Acceptance gates before Phase 2 is considered complete

- The app starts on Streamlit Community Cloud with the selected provider.
- A new conversation and a multi-turn conversation both work.
- Doctrine search returns the expected local passages and citation format.
- Map search returns licensed results and previews without breaking tool cycles.
- Exhibits render correctly in chat.
- Word and PowerPoint exports preserve titles, citations, and exhibit information.
- User document upload works and remains session-only.
- The automated answer check still runs at most once per question and can trigger a correction pass.
- Web search citations are retained, source exclusions are effective, and source links render.
- Optional password gating and optional GitHub logging work without exposing secrets.
- No Anthropic runtime dependency remains after cutover; no proprietary provider assumptions leak into core workflow code.

## Working rule

Treat `main` as the untouched reference. All recovery work stays on `recovery/provider-independent` until the user approves a tested release. Never commit API keys, tokens, populated `.env` files, or Streamlit secrets.
