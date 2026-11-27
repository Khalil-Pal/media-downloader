# Sandy Squirrel Bot

Read this file first when resuming work. Start with the relevant entries in the repository map and run `git status --short --branch` and `git log -5 --oneline` to catch changes since the recorded baseline. After a meaningful change, update this handoff with what shipped, what was verified, and any work that remains.

## Project and recent progress

Sandy Squirrel is an async Python Telegram bot for downloading media, extracting MP3 audio, converting files, and selling plans through manual payment review. Users can choose English, Arabic, or Russian and switch between Downloader and Converter modes. Railway is the deployment target described by the code. Docker uses Python 3.11.

The source baseline reviewed on 2026-11-24 was `main` at `05e9790`, matching local `origin/main` with a clean worktree before this handoff was added.

- Current workspace changes replace the time-based free trial with a one-time allowance, simplify the three localized download guides, add TikTok video and share links, and improve image, MP3, and DOCX-to-PPTX conversion quality.
- The workspace also includes audited manual plan grants, download timing, and specific regression coverage for YouTube retries and the large-file Telethon path.
- `05e9790` changed `/broadcast` to skip the configured admin and report failed recipients.
- `753f46a` added YouTube download retries with alternate extractor clients. `b2f725f` and `19a8230` corrected user identification in the download flow and guarded URL messages with no sender.
- `d17a630` added upgrade-flow regression tests and the Tier 2 Docker verifier. The earlier plan refactor (`360a55e`, `da1946e`) consolidated plan rules, moved usage counters onto `users`, and removed plan priority.
- Tier 2 conversion, PostgreSQL persistence, statistics, plan enforcement, manual payment review, and admin commands are implemented. The README roadmap and the plan audit describe older states of those features. Use the current source and tests for behavior.

## Repository map

| Area | Start here |
| --- | --- |
| Startup and routing | `main.py` bootstraps cookie files, configures logging, installs the message and callback middleware, and initializes the DB. `handlers/__init__.py` defines router order. `WEBHOOK_URL` selects Railway webhook mode at `/webhook` using `PORT`. Without it the bot polls. |
| Profile, menu, and language | `middlewares/user_profile.py` registers or refreshes Telegram profiles before handlers run. `handlers/commands.py` owns `/start`, `/help`, `/quality`, `/cancel`, and `/stats`. `handlers/language.py` manages language and mode, `handlers/menu.py` owns the photo menu (`main_menu.jpg`), plan display, and legacy payment callbacks, and `handlers/admin.py` owns `/users`, `/broadcast`, and `/grantplan`. |
| Downloads | `handlers/downloader_handler.py` handles `/download`, `/audio`, and pasted URLs. `handlers/common.py` stores quality-picker URLs by short token. `handlers/callbacks.py` handles quality and cancellation and passes the clicking user's ID to `_run_download()`. `utils/validators.py` handles HTTP(S) validation and platform detection. |
| Media processing | `services/downloader.py` runs yt-dlp, handles progress and cancellation, normalizes video for Telegram with FFmpeg/ffprobe, and cleans up download sessions. TikTok uses yt-dlp's long-link and share-link extractors. YouTube uses configured Deno with the existing bgutil setup, or Node on PATH for local yt-dlp JavaScript when Deno is unavailable. The existing client order also handles missing-format and bot-check errors. Instagram retries public yt-dlp extraction after a cookie-backed metadata 401 before using `services/instagram_downloader.py` (Instaloader). `bootstrap.py` and `services/cookie_files.py` handle optional cookie files. |
| Conversions | `handlers/convert_handler.py` handles incoming documents, video, and audio, target callbacks, Telegram transfer, and cleanup. `services/converter.py` owns `supported_targets()`, the conversion semaphore, file processing, and error keys. |
| Plans and payment | `services/payments.py` owns the catalog, entitlements, and accounting. `services/plans.py` re-exports the catalog for existing callers. `handlers/payment_handler.py` owns `/upgrade`, proof handling, `/approve`, and `/reject`. The older numeric-ID `pay:` flow is still routed through `handlers/menu.py`. |
| Persistence and stats | `services/db.py` creates and migrates PostgreSQL tables at startup and implements an in-memory store when `DATABASE_URL` is unset. `users` holds profile, mode, plan, quota, and reference-payment state. `user_plans`, `payments`, `cancelled_payment_refs`, `admin_plan_grants`, and `stats` support plan display, legacy payments, cancellation history, manual grant history, and download totals. `services/user_store.py` and `services/stats.py` wrap DB calls. |
| Configuration and translations | `config/settings.py` loads environment variables into a shared settings object. `config/logging_config.py` configures console and rotating file logs. `utils/i18n.py` reads root `en.json`, `ar.json`, and `ru.json` and falls back to English. `utils/rate_limiter.py` is shared by both media flows. |

## Behavior to preserve

- **Entitlements.** Free includes 3 total downloads shared by video and audio, 2 conversions, and a 500 MB plan cap. My Plan shows both remaining balances. The new `users.free_downloads_used` and `users.free_conversions_used` counters start at zero for existing accounts, have no time reset, and persist across paid plan changes. Downloader Pro and Converter Pro cover their respective features. All-in-One and Annual cover both. Packages use one shared balance for downloads and conversions. The admin bypasses plan rules, while system limits still apply. Paid expiry is checked lazily. Check access before work and recheck at callback or execution time. Count usage after successful Telegram delivery. The catalog's 1080p and playlist fields are reserved metadata.
- **Manual payments.** `/upgrade` uses USD, ILS, or RUB and an `SSB-<user_id>-<suffix>` reference. Preserve the pending/cancelled reference checks and the 30-minute proof intent window. Pending status alone leaves ordinary conversion uploads available. Explicitly referenced proof can be matched to a user's pending or cancelled request. The payment routers precede the converter so they can claim valid proof submissions. The legacy flow also requires explicit receipt intent.
- **Downloads.** Welcome, Help, and About show the paste-link and pick-quality flow. Keep validation, preflight, metadata and actual-size checks, rate limiting, per-user cancellation, and session cleanup on the normal command and callback paths. `utils/validators.py` is the URL gate and recognizes YouTube, TikTok, Instagram, Threads, Facebook, X, Vimeo, Reddit, and Dailymotion for labeling. Quality and conversion picker state is in memory and can expire after a restart or eviction.
- **Conversion targets.** Tier 1 covers audio/video to MP3 (FFmpeg), PNG/JPG/WebP (Pillow), Office to PDF (LibreOffice), and Markdown to PDF (Python-Markdown and WeasyPrint). Tier 2 covers PDF to DOCX/PPTX (LibreOffice), Markdown (PyMuPDF4LLM with PyMuPDF text fallback), or XLSX (Camelot and openpyxl), plus DOCX to PPTX (python-docx and python-pptx). Tier 2 PDF inputs need a text layer and XLSX output needs usable tables. LibreOffice jobs use isolated profiles. Preserve the localized Tier 2 caveats and keep target availability in `supported_targets()`.
- **Conversion quality.** MP3 conversion uses LAME variable bitrate. Images apply EXIF orientation and preserve compatible color profiles and WebP transparency. PNG to WebP uses lossless encoding at WebP's 8-bit channel depth. JPEG uses 4:4:4 chroma for color images. DOCX sections are split across successive slides when needed, with wrapping and text autofit.
- **Telegram delivery and copy.** Both handlers currently use aiogram for output up to 50 MiB and `services/telethon_uploader.py` above that threshold. Telethon authenticates as the bot using `BOT_TOKEN`, `API_ID`, and `API_HASH`. `LOCAL_BOT_API_URL` configures the aiogram session. `generate_session.py` is an older interactive personal-session helper outside the runtime upload path. Update all three locale files together and preserve placeholder names and the handler's parse mode.

## Run and verify

- Run commands from the repository root. Install dependencies with `python -m pip install -r requirements.txt`. Copy `.env.example` to `.env` for local configuration and run `python main.py` with a development bot token. See `config/settings.py`, `main.py`, and `bootstrap.py` for additional variables. FFmpeg/ffprobe, LibreOffice (`soffice`), and WeasyPrint system libraries are needed for the corresponding features. Docker bundles them and the Deno YouTube tooling. `docker-compose.yml` mounts downloads and logs. `nixpacks.toml` describes an alternate build.
- Use the following PowerShell commands for the local suite. The dummy token and blank DB URL keep these checks independent of live Telegram and PostgreSQL. `python` from an activated environment also works in place of the venv path.

```powershell
$env:BOT_TOKEN = '123456:test-token'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:DATABASE_URL = ''
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py' -v
```

- `tests/test_plan_enforcement.py` covers entitlements and accounting. `tests/test_upgrade_flow.py` covers payment flows, middleware, and localized UI. `tests/test_tiktok_downloads.py` checks URL routing against the installed yt-dlp extractors. `tests/test_converter_tier2.py` covers converter behavior and real conversions that work without LibreOffice. `.github/workflows/tier2-conversion-verification.yml` builds Tier 1 and Tier 2 images, compares image sizes, runs the unit suite in Docker, and runs `tests/tier2_docker_verify.py` for the real Tier 2 paths and concurrent LibreOffice jobs.
- Keep `.env`, Telegram credentials and sessions, cookie files, temporary downloads, and logs out of Git. Use `.env.example` for placeholders. `setup_multilang.py` contains historical scaffolding. Edit the active source and locale files directly.

## Admin plan grants and download timing

- The configured admin can run `/grantplan <user_id> <plan>`, for example `/grantplan 123456789 all_in_one`. Run `/grantplan` for the paid plan keys. The target must already have started the bot. The grant uses the catalog duration and can replace an active plan and its unused credits only with `--replace`. Pending payments require review through the existing payment flow. Each grant and its audit record commit together in PostgreSQL.
- `ADMIN_ID` bypasses plan eligibility and quotas. The app cooldown exemption is a separate pending decision. `/approve <reference>` continues to activate a pending paid request.
- Logs correlate the `source_seconds` yt-dlp transfer and its built-in processing, `telegram_prepare_seconds` FFmpeg preparation, and `telethon_seconds` for files over 50 MiB by the download session ID. A local 64 MiB HLS transfer with 120 ms simulated latency per fragment took a median of 5.43 seconds with one worker and 2.02 seconds with three workers across three trials each. All runs matched the source checksum. Keep current production concurrency until actual bot timings establish the bottleneck. Preserve YouTube's extractor clients, cookies, Deno provider, chunk sizing, and large-file delivery path.

## Verification baseline

- On 2026-11-24, all 66 tests passed on Windows with Python 3.14.3, a dummy bot token, the in-memory store, and yt-dlp `2026.11.23` installed in a temporary directory. The suite covers YouTube retry settings and the large-file Telethon branch with mocks. All three locale files had the same 162 keys. Windows asyncio required loopback access outside the managed sandbox.
- On 2026-11-27, the workspace `.venv` was updated to the yt-dlp `2026.11.23` pin and passed `pip check` and all 66 tests. The local `.env` had polling and in-memory storage selected. Dotenv reported syntax warnings at lines 33 and 39–41. FFmpeg and ffprobe were available on PATH. Deno and LibreOffice were absent from PATH.
- The 2026-11-27 Telegram test confirmed Facebook, Reddit, and TikTok video and audio. Follow-up diagnostics reproduced the affected Instagram reels as public downloads and resolved YouTube's missing formats locally with Node 24. The reported reels produced an MP4 and an MP3. The reported YouTube Short produced both formats. These downloader checks used no account cookies or Telegram delivery. All 68 tests passed, including regression coverage for the public Instagram retry and YouTube runtime/client selection.
- Live TikTok checks produced an MP4 from a video link and an MP3 from a share link. A separate WAV-to-MP3 conversion produced a variable-bitrate file verified with ffprobe. Image and PPTX regression tests used real output files.
- A disposable PostgreSQL 18.7 cluster verified migration reruns, concurrent grants, payment guards, stale expiry protection, audit rollback, and persistence. Real FFmpeg remuxed a 60.3 MiB H.264/AAC test video and kept its original dimensions.
- Docker and `soffice` were unavailable on PATH. Real LibreOffice conversion, live YouTube extraction on the deployed bot, and live Telegram uploads still need verification. `TIER2_CONVERSIONS.md` and `PLAN_ENFORCEMENT_AUDIT.md` contain historical implementation and verification details.
