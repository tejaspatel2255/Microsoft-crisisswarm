# CrisisSwarm Production Readiness Audit

| Finding | Status | Proof (File & Test) |
| :--- | :--- | :--- |
| Wrong zone coordinates | fixed | `core/scenario.py`, `agents/routing.py`, `tests/test_regressions.py::test_zone_name_not_stolen` |
| Dropped zones | fixed | `core/parsing.py`, `agents/triage.py`, `tests/test_regressions.py::test_unicode_zones` |
| Invented numbers | fixed | `core/parsing.py`, `agents/triage.py`, `agents/routing.py`, `tests/test_regressions.py::test_no_zones_is_error` |
| Map shown in the wrong city | fixed | `core/scenario.py`, `dashboard/app.py`, `tests/test_regressions.py::test_unknown_city_has_no_fake_pins` |
| LLM overwrites ETAs | fixed | `agents/routing.py`, `tests/test_regressions.py::test_llm_cannot_override_eta` |
| No output validation | fixed | `core/schemas.py`, `core/validators.py`, `tests/test_schemas.py`, `tests/test_validators.py` |
| No resource inventory | fixed | `core/inventory.py`, `core/validators.py`, `tests/test_validators.py::test_inventory_exceeded_blocks` |
| Blocked roads missing from ETAs | fixed | `agents/routing.py` (appends blocked-road notice to narrative) |
| Alerts not really sent | fixed | `core/delivery.py`, `agents/comms.py`, `dashboard/app.py`, `tests/test_pipeline.py` |
| Verifier runs after comms | fixed | `core/swarm.py`, `tests/test_dashboard.py` |
| Approval without identity | fixed | `core/approval.py`, `dashboard/app.py`, `tests/test_dashboard.py` |
| Malformed output continues | fixed | `core/swarm.py`, `core/agent_llm.py`, `tests/test_regressions.py::test_malformed_triage_stops_pipeline` |
| No client timeouts | fixed | `core/groq_client.py`, `core/llm_provider.py`, `tests/test_groq_client.py::test_timeout_then_success` |
| Quota handling | fixed | `core/groq_client.py`, `tests/test_groq_client.py::test_429_then_success` |
| Shared global state | fixed | `core/groq_client.py`, `core/context.py`, `tests/test_groq_client.py::test_two_contexts_do_not_share_disabled_state` |
| Ping on page load | fixed | `dashboard/app.py` (moved to sidebar `Test Groq connection` button) |
| Truncated JSON | fixed | `core/groq_client.py`, `tests/test_groq_client.py::test_finish_reason_length_retries_with_4096` |
| Single provider | fixed | `core/llm_provider.py`, `tests/test_groq_client.py::test_fallback_provider_used_when_groq_429` |
| No persistence | fixed | `core/store.py`, `tests/test_store.py` |
| Unlabeled offline fallback | fixed | `core/agent_llm.py`, `dashboard/app.py` (`DEGRADED: heuristic fallback used`) |
| No login | fixed | `core/security.py`, `dashboard/app.py`, `tests/test_security.py::test_password_compare` |
| HTML injection | fixed | `dashboard/app.py`, `core/report_export.py`, `tests/test_regressions.py::test_html_report_escapes` |
| PDF crash | fixed | `core/report_export.py`, `tests/test_regressions.py::test_pdf_survives_markup` |
| Missing fonts | partly | `core/report_export.py` (Helvetica fallback works; `fonts/DejaVuSans.ttf` & `DejaVuSans-Bold.ttf` need manual download) |
| Prompt injection | fixed | `core/context.py`, `core/situation.py` (`<scenario>` tags + guard) |
| Personal data to the LLM | fixed | `core/security.py`, `dashboard/app.py`, `tests/test_security.py::test_redact_pii` |
| Secrets in the Docker image | fixed | `.dockerignore`, `docker-compose.yml` |
| Dotenv override | fixed | `config.py` (`load_dotenv(override=False)`) |
| Root container | fixed | `Dockerfile` (`USER 10001`) |
| No tests or CI | fixed | `tests/`, `.github/workflows/ci.yml` |
| Duplicated orchestration | fixed | `dashboard/app.py`, `scripts/` |
| Unpinned dependencies | fixed | `requirements.txt` |
| False README claims | fixed | `README.md` |
| Accessibility | fixed | `dashboard/app.py` (warning banner, `st.chat_message`) |

## Still Open & Recommended Next Steps
1. **DejaVu Fonts (`fonts/DejaVuSans.ttf`, `fonts/DejaVuSans-Bold.ttf`)**: Download and place in `fonts/` for full non-Latin PDF rendering.
2. **Ruff `E402` warnings**: Ignore `E402` in `ruff.toml` or move `logger = logging.getLogger(__name__)` below imports in `core/agent_llm.py`, `core/swarm.py`, and `dashboard/app.py`.
3. **Production DB**: Replace local SQLite (`core/store.py`) with Postgres for multi-instance or cloud deployments.
