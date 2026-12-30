# Friends Expense Tracker

One group, one private spreadsheet, one API writer. The independent React client talks to FastAPI over JSON. All financial decisions are made by the API. The interface uses system colours and adjustable CSS in frontend/style.css pending the owner's design.

## Run on Windows

1. Extract the ZIP to a writable directory. Install Python 3.12 or newer with the Windows py launcher if needed.
2. Double-click Start.cmd. It creates a project virtual environment and installs backend packages from PyPI. Internet access is needed for installation. The compiled client is included.
3. Open http://localhost:8000 and choose **Create the first group**. Use the generated setup key printed in the terminal. Keep the window open. Ctrl+C stops the server.
4. Copy the shared invitation shown after creation. Use a different browser profile for a second member. Friends → Generate new shared code replaces a lost code. The Friends form can instead reserve a specific name and produce a private single-use code.
5. Reuse the same browser profile and origin. Lock ends access in that tab. An optional 6–12 digit PIN is requested on unlock. Access requires the registered browser key even with the right PIN. Clearing site data removes this key. Avoid private browsing for real records.

The launcher runs a local development ledger in .local/ledger.json. Keep .local/config.json with it and protect both files. A restart preserves records. Local data is independent of Google Sheets. To start a shared group, configure the cloud API below. No automatic migration from local mode is performed.

On Linux or macOS create a virtual environment, activate it, install with `python -m pip install -r backend/requirements.txt` and run `python backend/local.py`. Always use localhost for this build.

## Google Sheets and deployment

Use a **dedicated existing spreadsheet** and enable the Sheets API in the service account's Google Cloud project. Share that file with the service account email as an editor. Keep the sheet private from group members. Use a blank workbook or the exact headers in backend/storage.py. Missing tabs are created on first data access. The default unrelated sheet may remain. Never sort individual columns, insert formulas, rename tabs, edit or append rows while the API is running.

Set these environment variables on the API host only.

| Variable | Value |
| --- | --- |
| GOOGLE_SERVICE_ACCOUNT_JSON | Full service account JSON from a secret store, with valid JSON escaping |
| SHEET_ID | Spreadsheet ID from its URL |
| APP_SECRET | Stable random secret of at least 32 characters. Back it up securely. Changing it invalidates PIN and invitation checks. |
| SETUP_KEY | Separate high-entropy random value for first group creation, at least 16 characters |
| FRONTEND_ORIGIN | Exact frontend origin including HTTPS, without a trailing slash |
| LOCAL_FILE | Leave unset in production. Setting a path selects local file storage. |

Generate each secret independently with `python -c "import secrets; print(secrets.token_urlsafe(40))"`. Do not put credentials in the frontend, source tree, screenshots or Git. Only the initial operator should know the setup key.

- **Render** — Use render.yaml from the project root or set backend as the service root. Install with `pip install -r requirements.txt`. Start with `uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1`. Use one instance. Avoid overlapping writers during deployment by pausing writes and stopping the old process before enabling the replacement. Configure trusted proxy addresses for real client IPs and enforce HTTPS. /health checks process liveness only.
- **Vercel** — Use frontend as project root. Set VITE_API_URL to the public HTTPS API origin without /api or a trailing slash. Run `npm ci` and `npm run build` on Node 24 with dist as output. Rebuild when changing the API URL. Use the same stable frontend hostname for every release. The included dist targets localhost and must be rebuilt for cloud use.
- **First verification** — Create the group from its final frontend origin. Check that the six tabs were created, join on a second device and record a small test expense in a staging workbook. Restart the API and check the shares, activity ID and balances again. Use a separate empty workbook and secrets for real use.
- **Installable web app** — The production build includes a manifest, icons and a service worker with an offline message. It requires connectivity for financial actions. No offline transaction queue or cached financial data is used.

## Data model and accounting

| Tab | Contents |
| --- | --- |
| MEMBERS | UUID, display name, status, role, join and update times |
| EXPENSES | UUID, description, integer paise, payer, date, notes, creator, timestamps, status and category |
| PARTICIPANTS | UUID, expense ID, member ID and share in paise |
| SETTLEMENTS | UUID, sender, receiver, paise, date, status, notes, recorder and creation time |
| SETTINGS | Key and value pairs for keyed invitation and PIN digests, activation digests and public device keys |
| ACTIVITY_LOGS | Operation UUID, actor, action, entity type and ID, keyed request fingerprint and UTC timestamp |

Each active expense counts as one visit. Dates default to Indian time. The payer comes first, followed by the unique submitted participants. Integer division assigns one extra paise to each of the first remainder participants. The ledger includes inactive members' prior balances. It computes paid minus assigned shares plus confirmed payments sent minus confirmed payments received. Every commit checks share totals, referenced participants, duplicate IDs and a zero group net.

Members may record expenses for another active payer. The creator or admin may edit or soft-delete a bill. Editing replaces the split and requires active participants. Deletion retains the original rows. Settlements stay on record even after a bill changes. Pending payments reserve no funds. Either party or the admin can record pending payments. Only the receiver or admin can confirm or reverse a confirmed payment. The sender may cancel a pending payment. Confirmation rechecks both balances under the lock. Suggestions pair largest debts and credits first with a heap. This heuristic has no global minimum guarantee.

## API and identity

Open /docs for the endpoint catalogue or /openapi.json for schemas. The browser implementation in frontend/api.ts serves as the signing example. Monetary inputs are positive integer paise up to 99,999,999,999 per entry. Every write uses a fresh canonical UUID Idempotency-Key. Reuse that UUID and identical body only for retries of the same operation.

Registration sends name, code, optional pin and key (base64 raw P-256 public point). The group code only creates new names. A reserved name needs its private activation code. The non-exportable private key stays in IndexedDB. Browser binding is software-based, with no hardware attestation. The user must trust the browser and the frontend host. Each profile should belong to one person.

Authenticated calls send X-Member, X-Time (Unix seconds within five minutes), Idempotency-Key, X-Session and X-Signature. Sign the newline-joined member UUID, time string, operation UUID, uppercase HTTP method, path starting with /api and exact UTF-8 body (empty for GET). Use ECDSA P-256 SHA-256 with a base64 64-byte raw signature. POST /api/unlock uses the same signature without a session and accepts a pin field, empty if unset. Sessions expire after 12 hours. Lock clears the current tab's token. The per-IP fixed minute window permits 15 setup/join/unlock calls and 180 other requests. Add edge rate limits on public deployments.

## Recovery and scaling

The repository interface uses load and commit. One process serializes operations with a lock. Complete input and ledger validation precede a Sheets batchUpdate containing changed rows and the operation log. The service reads the workbook back before acknowledging success. Reads can reuse the verified snapshot for ten seconds. Quota retries use exponential backoff with jitter. Uncertain writes are never automatically resubmitted.

**This is an application-level safeguard. Google Sheets does not give this app relational transactions or cross-process locking.** Only run one writer, including during maintenance. A 4 MB request limit, Sheets capacity, quotas, server memory and full-ledger reads constrain practical size. There is no fixed member count. For multiple API replicas or large histories replace the snapshot repository with PostgreSQL transactions, uniqueness constraints and indexed queries.

1. On an ambiguous timeout, the process pauses storage access for 190 seconds. Wait for any in-flight operation to finish before restarting. Check ACTIVITY_LOGS for the operation UUID and compare the corresponding records. An acknowledged retry with the same request returns the existing entity ID. Avoid submitting the same payment with a new UUID.
2. If verification shows a mismatch, stop writes. Preserve a copy of the workbook, compare all six tabs with version history, restore a consistent version if necessary, then restart and verify totals. The log contains fingerprints, so it cannot reconstruct prior edited values. Maintain separate protected backups.
3. For a lost device, verify the person independently, stop the API, and run `python recover.py MEMBER_UUID` in backend with the same environment as the API. For local mode set LOCAL_FILE to the absolute .local/ledger.json path and load APP_SECRET and SETUP_KEY from .local/config.json. Confirm the UUID. Deliver the new single-use activation code privately. Restart the API. The friend joins from a fresh browser profile with the exact saved name and this code. The old device loses access. Never use the shared invitation to recover an identity.

## Development and checks

From frontend run `npm ci`, then `npm run dev` for port 5173 or `npm run build` for type checking and production compilation. In backend use an isolated Python environment with `python -m pip install -r requirements-test.txt`. Set the API variables above and use `uvicorn main:app --workers 1` for development. The tests set isolated local configuration automatically.

- `python -m pytest -q` runs ledger, identity, concurrent write, failure recovery, scaling and simulated Sheets tests.
- `python browser_test.py` uses installed Chrome through Playwright, a localhost frontend build and free ports 5173 and 8000. Stop other local servers first. The browser test uses a temporary ledger and separate mobile-width profiles.

The included checks use local files and simulated Sheets responses. Live Google credentials, hosting configuration and physical Android installation require separate verification.
