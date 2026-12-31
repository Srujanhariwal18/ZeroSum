# ZeroSum · Shared expenses

One group, one private spreadsheet, one API writer. The independent React client talks to FastAPI over JSON. All financial decisions are made by the API. Choose Food, Petrol, Tea or Others. Type an expense name for Others. The other three use the category as the default description. The phone and desktop layouts share a single set of controls. Friends enter a name and the shared code. The admin approves each browser before it can access any financial data.

## Open an existing Sheets installation on Windows

Double-click **Open-ZeroSum.cmd**. Keep its window minimized and use your original browser profile at http://localhost:8001. Close the window to stop the app. If you see a join screen, check the browser profile before requesting a new account.

This shortcut uses the existing Python environment and original per-sheet keys under `%LOCALAPPDATA%\ZeroSum`. It expects `connection.json` in that folder with two strings, `workbook` for the spreadsheet ID and `credential` for the absolute path to your Google service account JSON file. Keep these files outside the repository. Use the setup below for a new installation.

## Check your database

Open the **ZeroSum** tab in your private Google Sheet. It shows names, rupees, all-time totals, the latest 15 expenses and the latest 10 payments. Edit records in the app. Only active bills and confirmed payments count towards the totals. The source tabs can stay hidden. Use View → Hidden sheets to inspect them. Hiding tabs does not restrict access, so keep the workbook private.

On this PC, either Windows shortcut opens the saved workbook. To install the live view once for another configured workbook, run `& "$env:LOCALAPPDATA\ZeroSum\venv\Scripts\python.exe" -B backend\overview.py` from the project directory. The installer leaves an existing ZeroSum tab untouched.

## Quick start on Windows

Use PowerShell with Git and the Windows Python launcher for Python 3.12 or newer. The built frontend is included. Node.js is only needed to rebuild it.

```powershell
git clone https://github.com/Srujanhariwal18/ZeroSum.git
Set-Location ZeroSum
.\Start.cmd local
```

If you already have the repo, run `git pull --ff-only` in it and then `.\Start.cmd local` for the separate offline ledger. The launcher installs Python packages from PyPI on first use. Open [localhost:8000](http://localhost:8000). Keep the terminal open. Ctrl+C stops the server. If necessary set `$env:ZEROSUM_PORT = '8100'` before starting and open the printed address. Reuse the same origin to retain browser access.

**No external API credentials are needed in local mode.** The launcher stores a private ledger and generated keys in `%LOCALAPPDATA%\ZeroSum\local`. It keeps the virtual environment in `%LOCALAPPDATA%\ZeroSum\venv`. To use another private directory outside the repository, set ZEROSUM_HOME before the first launch. Old installations with a repository-local .local directory are imported once when the new folder has no configuration. The originals remain in place. Keep them private. The launcher never uploads your local ledger to Sheets.

## How to use ZeroSum

1. **Owner** — Choose Owner setup once. Enter your name and the private setup key printed by the launcher. An owner PIN is optional. Keep that setup key private.
2. **Share** — Copy the group code displayed after setup or open Friends → Show group code. For an older installation with no viewable code, choose New group code. Rotation declines outstanding requests and leaves active members unchanged.
3. **Friend** — Open the same site on your own browser. Enter your name and group code. The waiting screen can be closed and reopened. No email, phone, password or PIN is required to join.
4. **Admin** — Open Friends. Check the request reference with your friend before approving. If you manually added the friend earlier, approval links that unclaimed profile and preserves its balance. A registered name always requires its existing device or recovery. Rejected requests grant no access.
5. **Return** — The approved browser opens the dashboard automatically. The session lasts 30 days unless locked or revoked. Unlock with your optional PIN, or leave the field empty if none was set. Use separate browser profiles for different people.
6. **Replace a lost device** — After verifying your friend privately, choose Friends → Manage member → Replace device. The existing device is revoked immediately. Send the single-use recovery code privately. Within 15 minutes the friend chooses Recover access and enters the saved name and recovery code. Existing records remain intact.

Both launcher modes are loopback only. Test with separate browser profiles on the same computer. For friends on their own phones, use a shared HTTPS deployment as described below. Choose a stable public site address before creating real accounts. Browser keys stay on their original site.

## Run against a Google spreadsheet from PowerShell

Enable the [Google Sheets API](https://developers.google.com/workspace/sheets/api/quickstart/python) and obtain a [service account JSON credential](https://developers.google.com/workspace/guides/create-credentials). Store the credential **outside the repository**. Create a blank spreadsheet and share it as Editor with the JSON file's client_email. In the URL, use the part between /d/ and /edit as the spreadsheet ID.

Run from the repository root, substituting your file path and ID.

```powershell
$env:GOOGLE_SERVICE_ACCOUNT_JSON = Get-Content -Raw -LiteralPath 'C:\Private\zerosum-service-account.json'
$env:SHEET_ID = 'YOUR_SPREADSHEET_ID'
.\Start.cmd sheets
```

Open [localhost:8001](http://localhost:8001). On a blank workbook the launcher generates APP_SECRET and SETUP_KEY and prints the setup key. It keeps per-workbook configuration under `%LOCALAPPDATA%\ZeroSum\sheets`. Protect and back up the matching config.json. An existing workbook requires its original config.json or both original APP_SECRET and SETUP_KEY environment variables. Do not start a second writer against a live workbook.

The launcher uses Google Sheets API v4 with service account authentication. There is no Google API key, OAuth client ID, Firebase API key, SMS gateway, email service or OpenAI key to configure. The service account key is private. Close the shell after use to clear its process-scoped environment.

**Source control** — This repository has no tracked .gitignore. Never commit config.json, .local, .env, service account files, backups, virtual environments or node_modules. Check staged paths and use explicit Git paths. For local-only exclusions add patterns to .git/info/exclude in your own clone.

On Linux or macOS install backend/requirements.txt in a virtual environment outside the repository, then use `python -B backend/local.py` or `python -B backend/local.py sheets`.

## Google Sheets and deployment

Use a **dedicated existing spreadsheet** and enable the Sheets API in the service account's Google Cloud project. Share that file with the service account email as an editor. Keep the sheet private from group members. Use a blank workbook or the exact headers in backend/storage.py. Missing tabs are created on first data access. The default unrelated sheet may remain. Never sort individual columns, insert formulas, rename tabs, edit or append rows while the API is running.

For a hosted API, set the following environment variables on the backend only. The frontend build uses only the public VITE_API_URL.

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
- **Vercel** — Use frontend as project root. Set VITE_API_URL to the public HTTPS API origin without /api or a trailing slash. Run `npm ci` and `npm run build` on Node 24 with dist as output. Rebuild when changing the API URL. Use the same stable frontend hostname for every release. The included dist uses the same origin as the API and must be rebuilt for cloud use.
- **First verification** — Create the group from its final frontend origin. Check that the six tabs were created, test a second registered device and record a small test expense in a staging workbook. Restart the API and check the shares, activity ID and balances again. Use a separate empty workbook and secrets for real use.
- **Installable web app** — The production build includes a manifest, icons and a service worker with an offline message. It requires connectivity for financial actions. No offline transaction queue or cached financial data is used.

## Data model and accounting

| Tab | Contents |
| --- | --- |
| MEMBERS | UUID, display name, status, role, join and update times |
| EXPENSES | UUID, description, integer paise, payer, date, notes, creator, timestamps, status and category |
| PARTICIPANTS | UUID, expense ID, member ID and share in paise |
| SETTLEMENTS | UUID, sender, receiver, paise, date, status, notes, recorder and creation time |
| SETTINGS | Keyed invitation and PIN digests, invitation seed, pending and decided requests, reset metadata and public device keys |
| ACTIVITY_LOGS | Operation UUID, actor, action, entity type and ID, keyed request fingerprint and UTC timestamp |

Each approved expense counts once. The original API field visits is preserved for compatibility. Dates default to Indian time. The payer comes first, followed by the unique submitted participants. For equal splits, integer division assigns one extra paise to each of the first remainder participants. Exact splits require custom_shares mapping every participant UUID to nonnegative integer paise summing to the full bill. The ledger includes inactive members' prior balances. It computes paid minus assigned shares plus confirmed payments sent minus confirmed payments received. Every commit checks share totals, referenced participants, duplicate IDs and a zero group net.

Members may record expenses for another active payer. These entries stay pending until that payer approves. Only approved expenses affect balances. Participants can dispute a bill and state their reason. The admin may reject it or send it back to the payer for approval. Edits by anyone other than the payer also need approval. The dashboard highlights outstanding reviews and checks the revision every 12 seconds in visible tabs. Expense update, deletion and review require the last updated_at as version in the JSON body. Stale requests receive 409. Deleted bills are excluded from ordinary API views. Admin activity is available under Friends. New audit entries capture before and after records. If the change exceeds 45,000 characters, only the participant count is retained alongside the expense fields. Old fingerprints cannot recover historical edits.

The creator or admin may edit or soft-delete a bill. Editing replaces the split and requires active participants. Deletion retains the original rows. Settlements stay on record even after a bill changes. Pending payments reserve no funds. Either party or the admin can record pending payments. Only the receiver or admin can confirm or reverse a confirmed payment. The sender may cancel a pending payment. Confirmation rechecks both balances under the lock. The planner finds a minimum transfer count for up to 16 nonzero balances by maximizing disjoint zero-sum subsets. Larger groups use a largest-first heap to bound computation time. The fallback does not guarantee a global minimum.

## API and identity

Open /docs for the endpoint catalogue or /openapi.json for schemas. The browser implementation in frontend/api.ts serves as the signing example. Monetary inputs are positive integer paise up to 99,999,999,999 per entry. Every write uses a fresh canonical UUID Idempotency-Key. Reuse that UUID and identical body only for retries of the same operation.

POST /api/group/join accepts name, code and the public key. A 202 response contains a request UUID and grants no member session. GET /api/group/join/status uses the request UUID as X-Member and a signature from the requesting key. It returns a session only after approval and only while this device is still registered. Requests appear in the admin overview. PATCH /api/group/requests/{id}/approve or /reject requires the admin's signed session. Issuing a new code declines all pending requests. Legacy codes work until replaced. Recovery credentials are single-use and expire in 15 minutes.

The browser generates a P-256 key pair. The public point is sent as base64 and the non-exportable private key stays in IndexedDB. This is software device binding. Anyone with access to the unlocked browser profile may use it. Lock shared computers and avoid private browsing for real records.

Authenticated calls send X-Member, X-Time (Unix seconds within five minutes), Idempotency-Key, X-Session and X-Signature. Sign the newline-joined member UUID, time string, operation UUID, uppercase HTTP method, path starting with /api and exact UTF-8 body (empty for GET). Use ECDSA P-256 SHA-256 with a base64 64-byte raw signature. POST /api/unlock uses the same signature without a session and accepts a pin field, empty if unset. Sessions expire after 30 days. Lock clears the browser profile's session token. The per-IP fixed minute window permits 15 setup/join/unlock/recovery calls and 180 other requests. Add edge rate limits on public deployments.

## Recovery and scaling

The repository interface uses load and commit. One process serializes operations with a lock. Complete input and ledger validation precede a Sheets batchUpdate containing changed rows and the operation log. The Sheets adapter replaces a named range called ZeroSumRevision within each write batch to detect stale snapshots across cooperating writers. Do not modify this range. Changed row intervals are read back for verification. A full read is used for larger or conflicting batches. The dashboard caches computed reports by revision and retrieves up to 20 recent bills and payments. Full lists are requested when opening their corresponding history screens. Reads can reuse the verified snapshot for ten seconds. Quota retries use exponential backoff with jitter. Uncertain writes are never automatically resubmitted.

**This is an application-level safeguard. Google Sheets does not give this app relational transactions or cross-process locking.** Only run one writer, including during maintenance. A 4 MB request limit, Sheets capacity, quotas, server memory and full-ledger reads constrain practical size. There is no fixed member count. For multiple API replicas or large histories replace the snapshot repository with PostgreSQL transactions, uniqueness constraints and indexed queries.

1. On an ambiguous timeout, the process pauses storage access for 190 seconds. Wait for any in-flight operation to finish before restarting. Check ACTIVITY_LOGS for the operation UUID and compare the corresponding records. An acknowledged retry with the same request returns the existing entity ID. Avoid submitting the same payment with a new UUID.
2. If verification shows a mismatch, stop writes. Preserve a copy of the workbook, compare all six tabs with version history, restore a consistent version if necessary, then restart and verify totals. The audit log alone cannot restore the entire workbook. Maintain separate protected backups.
3. For owner recovery or an offline reset, verify the person independently, stop the API, and run `python recover.py MEMBER_UUID` in backend with the same environment as the API. For local mode set LOCAL_FILE to the absolute ledger.json path in the private data directory and load APP_SECRET and SETUP_KEY from its config.json. Confirm the UUID. Deliver the new single-use activation code privately. Restart the API. Use Recover access in a fresh browser profile with the exact saved name and this code within 15 minutes. The old device loses access. Never use the shared invitation to recover an identity.

## Backups

Both launcher modes save the previous populated ledger on the first write each UTC hour in a backups subfolder of the private data directory. On a hosted API, set BACKUP_DIR to a private, persistent mounted directory to enable snapshots. Without it, no separate hosted snapshot is written. Backup files use authenticated encryption derived from APP_SECRET. Keep this key separately. The newest 168 hourly snapshots are retained. Arrange off-site replication of this directory. If the directory cannot be written the affected write fails.

With the original secret set, run `python backup.py /path/to/file.enc` from backend to verify a snapshot. With the API stopped, target a **new blank** spreadsheet or local file and append `--restore-empty`. Existing data is refused. Verify balances and revoke any restored keys that were superseded after the snapshot. Test recovery separately before pointing production at the restored workbook.

## Development and checks

From frontend run `npm ci`, then `npm run dev` for port 5173 or `npm run build` for type checking and production compilation. In backend use an isolated Python environment with `python -m pip install -r requirements-test.txt`. Set the API variables above and use `uvicorn main:app --workers 1` for development. The tests set isolated local configuration automatically.

- `python -m pytest -q` runs ledger, identity, concurrent write, failure recovery, scaling and simulated Sheets tests.
- `python browser_test.py` uses installed Chrome through Playwright, a same-origin frontend build and free port 18721. Stop other local servers first. The browser test uses a temporary ledger and separate mobile-width profiles.

By default the checks use local files and simulated Sheets responses. For the optional live integration test set GOOGLE_SERVICE_ACCOUNT_JSON and ZEROSUM_STAGING_SHEET to credentials and the ID of a fresh blank staging spreadsheet with one empty tab, then run browser_test.py from backend. Keep SHEET_ID pointed at a different workbook. The test writes synthetic financial records and leaves them in staging. It generates temporary test credentials, so use a disposable workbook only. Never set ZEROSUM_STAGING_SHEET to a working group. Live Google credentials, hosting configuration and physical Android installation require separate verification.
