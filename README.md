# CRM Event Console

A local revenue-operations dashboard that turns an append-only stream of synthetic CRM events into a current deal register, sales metrics, and a data-quality audit. No real contacts, credentials, remote APIs, or external messaging are used.

![CRM console dashboard after replaying the sample batches](docs/dashboard.png)

[View the mobile layout](docs/dashboard-mobile.png). Both images were captured from the running console in Chromium.

## Try it

```bash
python app.py --port 8000
# Open http://localhost:8000
python -m unittest discover -v
```

Python 3.11+ is recommended; the dashboard has no third-party dependencies. In GitHub Codespaces, run the same command from this folder, then open the forwarded port 8000 via the **Ports** panel. The application binds to all interfaces to support port forwarding. Keep the Codespaces port private. GitHub Actions can run the tests without needing to keep the server open. A GitHub file view does not itself run Python.

### Optional browser smoke test

From this folder, use Node.js to install Playwright (`npm install --no-save playwright` and `npx playwright install chromium`). Start a fresh local dashboard, then run `node scripts/browser-smoke.cjs`. It checks replay, stage filtering and mobile overflow and regenerates the two screenshots. Set `DASHBOARD_URL` to use a different port.

### Reproduce the workflow

1. The dashboard starts with both synthetic batches loaded. Inspect the current pipeline, closed win rate, accepted events, and distinct invalid rows.
2. Press **Reset**, then **Load batch A** and **Load batch B** to see separate incremental runs.
3. Press **Replay both**. No new event IDs should be inserted and aggregate metrics should not change.
4. Filter the current deal ledger by stage. **Download CSV** exports exactly the current stage selection; top-line metrics deliberately remain workspace-wide.

## Purpose, design, and real-world value

Sales and marketing teams need consistent reporting even when data arrives twice, out of sequence, or partly malformed. The dashboard illustrates how a small pipeline can surface those conditions before they distort operations reporting. For a property team, the same pattern can show which deals are at proposal, estimate open pipeline at face value, and isolate rejected records for a human to fix.

```text
Versioned CSV fixtures → validation / UTC normalization → immutable SQLite events
                                        ↘ reject fingerprints → quarantine audit
Latest event per deal + stage reach → JSON dashboard & stage-scoped CSV export
```

- Event IDs enforce idempotency. Reusing a valid ID with different content is quarantined rather than silently overwritten.
- Late records are retained, but do not replace a newer current deal event. UTC timestamps and event ID tie-breaking make the current ledger deterministic.
- Stage reach counts unique deals ever recorded at each stage; it is not a strictly sequential cohort conversion funnel. Win rate is won ÷ (won + lost) in the current ledger. Open pipeline is not a weighted forecast.
- The dashboard uses process-local, in-memory SQLite and demo fixtures; resetting or restarting resets the demo. It has no production authentication, customer uploads, Salesforce/HubSpot connector, historical forecasting, or multi-user access controls.
- Production next steps: authenticate and scope access; ingest a vetted source through incremental extraction or CDC; model deletions, currencies and event corrections; add PII minimization, audit retention, alerting and warehouse-level tests.

**Routes:** `/` dashboard, `GET /api/health`, `GET /api/dashboard?stage=all`, `GET /api/export?stage=all`, and `POST /api/batches` with JSON `{"action":"seed"}` (also `increment`, `replay`, `reset`).

The original persistent-DB CLI is retained:

```bash
python pipeline.py fixtures/batch_1.csv fixtures/batch_2.csv --db crm.sqlite
```

## Run and test directly on GitHub

- Open **Code → Codespaces → Create codespace**. The dashboard starts on forwarded port **8000** when the editor attaches. Open **Ports → 8000** if the dashboard doesn't open automatically. Keep forwarded ports private. If startup fails, run `python app.py --host 0.0.0.0 --port 8000` in the Codespace terminal.
- Open **Actions → Project tests → Run workflow** to run Python/HTTP tests and JavaScript syntax checks on GitHub. Manual runs require write access and the workflow file on the default branch. Pushes and pull requests trigger tests automatically.
- This repo can run independently. If it is private, visitors need collaborator access before they can open the code or start a Codespace. GitHub Codespaces usage is subject to the account's allowance and settings.
