# Test plan: #56, the Logs tab's lines in the database

Status: written on 2026-12-10, after the code and before its tests. Results in section 5.

## 1. Purpose

The Logs tab's lines were a ring of 2,000 in memory, lost on every restart. Both siblings keep them in SQLite: franklinwh-modbus-bridge f1e50de `store/db.py` `logs` (queued, written by a background flusher; 30 days) and franklinwh-direct-connect-bridge 902d312 `db.py` `app_logs` (the newest 50,000 rows, trimmed every 500 writes). Direct Connect's is the newer, so its limit is used; no age limit (owner, 2026-12-10, approving #56 without choosing MB's 30 days).

After this step, with `--settings`:

1. Every line also goes to a `logs` table in `modbus-bridge.db`. A log call only queues it; one writer thread writes batches, so logging never waits for the disk.
2. The newest 50,000 rows are kept; the table is trimmed every 500 writes.
3. At start, the tab shows the newest saved lines before the new ones, so lines from before a restart are there.
4. **Export** covers every saved line, not only the 2,000 in view; masking is unchanged.
5. Lines marked `console_only` (secrets) are never saved, as they never reach the tab.
6. A database that cannot be opened stops the start with the reason. A write that fails later is said once on the console and shown on the tab; logging goes on.
7. The queued lines are written when the bridge stops.

Without `--settings`: memory only, as before, and the tab says how to keep them.

## 2. Setup

The project `.venv`; temporary folders. No device, emulator or network. QuickJS in a scratch venv to parse the page's script.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Put 3 lines, flush, read | 3 lines oldest first, with level, name, message and device; `level_no` 20 for INFO | Missing or out of order |
| T2 | Cap 5, trim every 3, 10 lines | The newest 5 kept; never more than cap + trim − 1 rows | Oldest kept, or no trim |
| T3 | A restart: buffer A saves lines and closes; buffer B logs one line, then attaches to the same folder | B's tab shows A's lines, then its own; B's early line is saved too | Lines from before missing |
| T4 | A `console_only` line | Not in the tab, not in the table | Saved |
| T5 | A buffer of 3 with a store; 10 lines; Export | The export has all 10 | Only 3 |
| T6 | `GET /logs` with and without a store | `saved` has the cap; `null` without | Wrong |
| T7 | The db path is a folder | `LogStore` raises `OSError` naming the path | Starts anyway |
| T8 | The table is dropped while running; a line is logged | No exception; `error` set; one console line | Raises, or a line per log call |
| T9 | Close | Queued lines written; the thread ends | Lines lost |
| T10 | The page | The new note text; the script parses (QuickJS), a broken copy does not | Missing or a parse error |
| T11 | Mutation checks: (a) no `put` in `emit`; (b) no trim; (c) no preload in `attach` | T3/T5, T2, T3 fail | They pass |
| T12 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A long run with a full table (50,000 rows): the trim is tested at a small cap.
2. Two bridges sharing one settings folder: not supported.
3. The 30-day age limit FranklinWH Modbus Bridge also has: not chosen.

## 5. Results

Run on 2026-12-10. All passed.

| # | Result |
|---|---|
| T1 | Pass. |
| T2 | Pass: never more than 7 rows; the newest 5 kept. |
| T3 | Pass. Found and fixed during the run: `attach` queued the lines already in memory before reading the saved ones, so the writer could save them first and they showed twice. It now reads first. |
| T4 | Pass. |
| T5 | Pass: a view of 3, an export of all 10. |
| T6 | Pass. |
| T7 | Pass. |
| T8 | Pass: one console line over three failed writes; the tab keeps the lines. The test itself was flaky at first (6 in 30 runs): when the writer thread started after the test dropped the table, it made the table again. The test now waits for the writer first; 0 failures in 40 runs. |
| T9 | Pass (in T3). |
| T10 | Pass: the branch parses; a broken copy gives "SyntaxError: expecting ')'". |
| T11 | Pass. (a) No `put`: 4 tests fail. (b) No trim: T2 fails. (c) No preload: T3 fails. |
| T12 | Pass: 771 passed (three runs); ruff clean; 166 files formatted; `mkdocs build --strict` clean. |
| Extra | On the emulator (0.3.3, 127.0.0.1:5502, stopped afterwards): the bridge with `--settings` logged 12 lines; after Ctrl-C and a new start, the tab showed those 12 before the new run's 12, and Export held both starts' "Web page:" lines. |
