# Amar's AI Assistant

A locally-running Personal AI Assistant that continuously observes your work activities, learns patterns, identifies AI-automatable tasks, and either executes them autonomously or delegates them to dynamically spawned sub-agents.

All data stays on your machine — no cloud dependency required.

## Features

- **5 observers** — window focus, file changes, git activity, clipboard, and terminal commands
- **Activity classification** — auto-categorises every window switch into 11 work categories
- **Pattern mining** — detects app-switching habits, time-of-day rhythms, repetitive tasks, and context-switching costs
- **Work profiling** — peak productivity hours, focus session detection, estimated task durations
- **LLM-powered analysis** — generates weekly insights and actionable recommendations via Ollama, OpenAI, or Azure OpenAI
- **Semantic search** — ChromaDB vector store for natural-language search across past activities
- **8 agent templates** — PR description writer, standup summary, morning briefing, weekly report, code review, meeting notes, docs updater, test generator
- **Scheduled automation** — APScheduler runs agents on daily/weekly cron schedules and event triggers (e.g., git commit fires PR writer)
- **Approval tiers** — three levels of human oversight (auto, approve-once, always-ask) per agent template
- **Streamlit dashboard** — 8 pages: overview, timeline, explorer, patterns, agents, reports, search, chat
- **System tray** — pystray icon with all assistant actions (start, stop, status, profile, analyze, agents, index, dashboard, chat, quit) and native Windows toast notifications
- **Privacy first** — blocked app lists, title redaction patterns, clipboard redaction, all data stored locally

## Prerequisites

- Python 3.11 or higher
- [uv](https://docs.astral.sh/uv/) package manager (recommended) or pip
- Windows 10/11 (uses Win32 API for window tracking and toast notifications)
- Git (for repository monitoring)
- [Ollama](https://ollama.com/) (optional — for local LLM analysis)

## Installation

```powershell
# Clone / navigate to the project
cd "Amars AI Assistant"

# Create virtual environment and install
uv venv .venv
.venv\Scripts\Activate.ps1

# Install the package with all optional groups
uv pip install -e ".[dev,dashboard,agents]"
```

Install only what you need:

```powershell
# Core only (observers, learning, CLI)
uv pip install -e .

# With development tools (pytest, ruff)
uv pip install -e ".[dev]"

# With Streamlit dashboard
uv pip install -e ".[dashboard]"
```

## Configuration

Copy the example config and edit it to match your environment:

```powershell
Copy-Item config/settings.example.yaml config/settings.yaml
```

Key settings in `config/settings.yaml`:

| Setting | Description | Default |
| --- | --- | --- |
| `observer.poll_interval_seconds` | How often to capture the active window (seconds) | `5` |
| `observer.file_watch_directories` | Directories to monitor for file changes | `[]` |
| `observer.git_watch_directories` | Parent directories containing git repos | `[]` |
| `observer.clipboard_monitoring` | Enable clipboard text tracking | `false` |
| `observer.blocked_apps` | Apps to never record (password managers, etc.) | `["1Password", "KeePass"]` |
| `observer.redact_patterns` | Keywords to redact from captured window titles | `["password", "secret", "token"]` |
| `storage.database_path` | SQLite database location | `data/activities.db` |
| `storage.vector_db_path` | ChromaDB persistence directory | `data/chromadb` |
| `storage.retention_days` | Auto-purge data older than this many days | `90` |
| `llm.primary.provider` | LLM provider for analysis | `ollama` |
| `llm.primary.model` | Model name | `llama3.1:8b` |
| `llm.primary.base_url` | API endpoint | `http://localhost:11434` |
| `learning.min_activities_for_analysis` | Minimum activities before pattern detection runs | `50` |
| `learning.analysis_schedule` | How often to auto-analyse (`daily` or `weekly`) | `weekly` |
| `recommender.min_confidence` | Minimum confidence to surface a recommendation | `0.7` |
| `agents.max_concurrent` | Maximum agents running simultaneously | `3` |
| `agents.default_approval_tier` | Default human oversight level (1-3) | `2` |
| `notifications.system_tray` | Show system tray icon on start | `true` |
| `notifications.toast_notifications` | Send Windows toast notifications | `true` |

### LLM Provider Options

The assistant supports three LLM backends. Configure one as the primary provider:

```yaml
# Ollama (local, free, privacy-preserving)
llm:
  primary:
    provider: "ollama"
    model: "llama3.1:8b"
    base_url: "http://localhost:11434"

# OpenAI
llm:
  primary:
    provider: "openai"
    model: "gpt-4o"
    api_key_env: "OPENAI_API_KEY"

# Azure OpenAI
llm:
  primary:
    provider: "azure_openai"
    model: "gpt-4o"
    api_key_env: "AZURE_OPENAI_API_KEY"
    endpoint_env: "AZURE_OPENAI_ENDPOINT"
```

## Usage

All commands are available via the `amar-assist` CLI entry point.

### Start the Assistant

```powershell
amar-assist start
```

Starts all observers in the background, creates a session, and records activity until you press `Ctrl+C`:

- **Window monitor** — captures the active window title and process name every 5 seconds, classifies the activity, and auto-indexes to the vector store
- **File watcher** — detects file creates, modifications, and deletions in your configured directories (debounced at 5-second intervals to reduce noise)
- **Git monitor** — polls your repos every 30 seconds for new commits and branch switches; fires the `git_commit` event to trigger agents like the PR description writer
- **Clipboard monitor** — tracks clipboard text changes (opt-in via config), redacts sensitive content
- **Terminal logger** — captures PowerShell and bash command history

The assistant also starts the system tray icon (if enabled) and schedules automated agent runs.

### Check Status

```powershell
amar-assist status
```

Shows a summary of tracked activities and observer states:

```
╭─────────────────────── Status ───────────────────────╮
│ Amar's AI Assistant                                   │
│                                                       │
│ Activities tracked today: 342                         │
│ Activities this week: 1,205                           │
│ Total activities: 4,892                               │
│                                                       │
│ Window monitor: running                               │
│ File watcher: running                                 │
│ Git monitor: running                                  │
╰───────────────────────────────────────────────────────╯
```

### Analyse Patterns

```powershell
amar-assist analyze
```

Runs pattern detection on the last 7 days of activity, generates LLM-powered recommendations, and saves a markdown report. Sends a toast notification on completion.

- **App switching patterns** — detects frequent transitions between applications (e.g., VS Code → Chrome → Teams)
- **Time-of-day patterns** — identifies what you work on at different hours
- **Repetitive tasks** — finds activities that repeat often (candidates for automation)
- **Context switching** — measures how frequently you jump between different work categories

The report is saved to `data/reports/weekly-insights-YYYY-MM-DD.md`.

### Work Profile

```powershell
amar-assist profile
```

Builds a comprehensive work profile: peak productive hours, daily/weekly rhythms, estimated task durations, and detected focus sessions (sustained single-category work of 25+ minutes).

### Run an Agent

```powershell
# List all available agent templates
amar-assist agents

# Run a specific agent
amar-assist agent standup_summary
amar-assist agent pr_description_writer
```

### Semantic Search

```powershell
amar-assist search "debugging the auth flow"
```

Searches your activity history using natural-language queries against the ChromaDB vector store.

### Chat

```powershell
amar-assist chat
```

Opens an interactive chat session with the LLM, seeded with your last 7 days of activity context. Ask questions like "What did I work on yesterday?" or "Summarise my week."

### Index Activities

```powershell
# Index the last 30 days of activities into the vector store (default)
amar-assist index

# Index a custom range
amar-assist index --days 7
```

Backfills the ChromaDB vector store from the SQLite database. Useful after initial setup or if the vector store was cleared.

### Launch Dashboard

```powershell
amar-assist dashboard
```

Starts the Streamlit dashboard on `http://localhost:8501`. Requires `streamlit` (`pip install -e ".[dashboard]"`).

### Custom Config Path

```powershell
amar-assist start --config path/to/settings.yaml
```

## System Tray

When the assistant is running (`amar-assist start`), a system tray icon appears in the Windows notification area. Right-click the icon to access these actions:

| Menu Item | Action |
| --- | --- |
| **Start Monitoring** | Resume all observers after a stop |
| **Stop Monitoring** | Pause all observers and end the session |
| **Show Status** | Print activity counts and observer states to the console |
| **Work Profile** | Run work-profile analysis (peak hours, focus sessions, task durations) |
| **Run Analysis** | Run pattern detection and generate an LLM-powered report |
| **List Agents** | Print all available agent templates with descriptions and approval tiers |
| **Index Activities** | Index the last 30 days of activities into the vector store for semantic search |
| **View Dashboard** | Launch the Streamlit dashboard in a browser (`http://localhost:8501`) |
| **Open Chat** | Open an interactive LLM chat session in a new terminal window |
| **Quit** | Stop all observers and exit the assistant |

The tray icon also delivers Windows toast notifications for events like analysis completion.

> **Tip:** The tray is enabled by default. Set `notifications.system_tray: false` in `config/settings.yaml` to disable it.

## CLI Reference

| Command | Arguments | Description |
| --- | --- | --- |
| `start` | `--config PATH` | Start all observers and background services |
| `status` | — | Show activity counts and observer states |
| `analyze` | — | Run pattern detection and generate a report |
| `profile` | — | Display work profile analysis |
| `agents` | — | List all available agent templates |
| `agent` | `TEMPLATE_NAME` | Run a specific agent by template name |
| `search` | `QUERY` | Semantic search over past activities |
| `chat` | — | Interactive LLM chat with activity context |
| `index` | `--days N` | Backfill the vector store (default: 30 days) |
| `dashboard` | — | Launch the Streamlit dashboard |

## Activity Categories

The classifier automatically labels each window change into one of these categories:

| Category | Detected From |
| --- | --- |
| `coding` | VS Code, Visual Studio, JetBrains IDEs, vim, nano |
| `code_review` | GitHub/Azure DevOps PR URLs in browser |
| `documentation` | Markdown editors, Confluence, wiki pages |
| `communication` | Teams, Slack, Outlook, email clients |
| `research` | Browser with Stack Overflow, docs sites, search engines |
| `meeting` | Teams/Zoom/WebEx meeting windows |
| `devops` | Azure Portal, pipeline URLs, Docker, kubectl |
| `testing` | Test runner windows, Postman, browser DevTools |
| `design` | Figma, design tool windows |
| `admin` | File Explorer, Settings, Task Manager |
| `break` | Lock screen, screensaver, idle |

## Agent Templates

The assistant ships with 8 built-in agent templates:

| Template | Description | Approval Tier | Trigger |
| --- | --- | --- | --- |
| `pr_description_writer` | Generates PR descriptions from git diffs | Approve Once | `git_commit` |
| `standup_summary` | Daily standup summaries from recent activities | Auto | `daily_morning` |
| `morning_briefing` | Morning briefing with priorities and unfinished items | Auto | `daily_morning` |
| `weekly_report_generator` | Weekly productivity and insights reports | Auto | `weekly_friday` |
| `code_review_first_pass` | Initial code review pass on recent changes | Approve Once | `git_commit` |
| `meeting_notes_processor` | Processes and summarises meeting notes | Auto | Manual |
| `documentation_updater` | Identifies stale docs needing updates | Approve Once | Manual |
| `test_generator` | Generates test cases for code changes | Always Ask | `file_change` |

**Approval Tiers:**

| Tier | Level | Behaviour |
| --- | --- | --- |
| 1 | Auto | Low-risk actions execute without prompt |
| 2 | Approve Once | Ask once, then auto-approve future runs of the same template |
| 3 | Always Ask | Require human approval every time |

Override defaults per action type in config:

```yaml
agents:
  tier_overrides:
    generate_summary: 1     # Auto-execute summaries
    create_pr: 3            # Always require approval for PRs
    modify_files: 2         # Approve once for file modifications
```

## Dashboard

The Streamlit dashboard provides 8 pages accessible at `http://localhost:8501`:

| Page | Description |
| --- | --- |
| Overview | KPI metrics (today, week, total), activity by category and source, recent activity table |
| Activity Timeline | Hourly histogram, categories over time (area chart), daily activity count |
| Activity Explorer | Filter by category/source, text search, displays up to 200 activities with details |
| Patterns | Detected patterns with type/frequency/confidence; recommendations with accept/dismiss buttons |
| Agents | Recent agent execution history (status, errors), available templates reference |
| Reports | Browse and view weekly markdown reports from `data/reports/` |
| Search | Semantic search over ChromaDB-indexed activities |
| Chat | Interactive LLM chat seeded with 7 days of activity context |

Sidebar controls: time range selector (last hour through all time), auto-refresh toggle (30-second interval), manual refresh button.

## Architecture

```
Observer Layer            Learning Engine          Action Layer
┌───────────────┐     ┌────────────────────┐    ┌──────────────────┐
│ Window Mon.   │────▶│ Classifier (11 cat)│    │ Recommender      │
│ File Watcher  │────▶│ Pattern Miner      │───▶│ Agent Factory    │
│ Git Monitor   │────▶│ Profile Builder    │    │ Agent Scheduler  │
│ Clipboard Mon.│     └────────────────────┘    │ Execution Pool   │
│ Terminal Log. │                                └──────────────────┘
└───────────────┘                                       │
       │                                                │
       ▼                                                ▼
┌──────────────────────────────────────────────────────────────┐
│              SQLite + ChromaDB (local storage)                │
└──────────────────────────────────────────────────────────────┘
       │                                                │
       ▼                                                ▼
┌────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ System Tray    │    │ Toast Notifs    │    │ Streamlit UI    │
│ (pystray)      │    │ (WinRT)         │    │ (8 pages)       │
└────────────────┘    └─────────────────┘    └─────────────────┘
```

### Data Flow

1. **Observers** capture raw events (window switches, file changes, git commits, clipboard, terminal commands)
2. Events are classified, stored in SQLite, and auto-indexed into ChromaDB
3. The **Learning Engine** runs pattern detection and builds work profiles
4. The **Recommender** sends patterns to the LLM and generates actionable recommendations
5. The **Agent Scheduler** fires agents on cron schedules or event triggers
6. The **Agent Factory** executes templates with approval-tier gating
7. Results surface via CLI, dashboard, system tray, and toast notifications

## Project Structure

```
Amars AI Assistant/
├── pyproject.toml                  # Build config, dependencies, CLI entry point
├── config/
│   ├── settings.example.yaml      # Example configuration
│   └── settings.yaml              # Active configuration (gitignored)
├── data/                           # Runtime data (gitignored)
│   ├── activities.db              # SQLite activity database (WAL mode)
│   ├── chromadb/                  # Vector embeddings
│   └── reports/                   # Generated analysis reports
├── docs/
│   └── personal-ai-assistant-project-plan.md
├── scripts/
│   ├── startup.vbs                # Windows auto-start script (login launch)
│   └── _chat.bat                  # Generated batch file for chat terminal
├── src/amars_ai_assistant/
│   ├── __init__.py
│   ├── __main__.py                # python -m amars_ai_assistant support
│   ├── main.py                    # CLI entry point & Assistant orchestrator
│   ├── config.py                  # Pydantic settings models, YAML loader
│   ├── llm_client.py             # OpenAI SDK wrapper (Ollama/OpenAI/Azure)
│   ├── observer/
│   │   ├── __init__.py            # Exports all 5 monitors
│   │   ├── window_monitor.py      # Win32 active window capture
│   │   ├── file_watcher.py        # Watchdog file system monitor
│   │   ├── git_monitor.py         # Git commit & branch tracker
│   │   ├── clipboard_monitor.py   # Clipboard text change tracker
│   │   └── terminal_logger.py     # PowerShell/bash history reader
│   ├── learning/
│   │   ├── __init__.py            # Exports classifier, miner, profiler
│   │   ├── classifier.py          # 11-category activity classifier
│   │   ├── pattern_miner.py       # 4 pattern detection algorithms
│   │   └── profile_builder.py     # Work profile (daily/weekly/focus)
│   ├── recommender/
│   │   └── analyzer.py            # LLM prompt builder & report generator
│   ├── agents/
│   │   ├── __init__.py            # Exports factory, pool, registry
│   │   ├── templates.py           # 8 agent templates, approval tiers
│   │   ├── factory.py             # Agent execution engine
│   │   ├── pool.py                # Concurrent execution pool
│   │   ├── scheduler.py           # APScheduler cron & event triggers
│   │   └── pr_writer.py           # PR description generator
│   ├── storage/
│   │   ├── __init__.py            # Thread-safe SQLite (activities, sessions, patterns)
│   │   └── vector_store.py        # ChromaDB semantic search
│   └── ui/
│       ├── __init__.py            # Exports tray & notifications
│       ├── dashboard.py           # 8-page Streamlit dashboard
│       ├── system_tray.py         # pystray icon with menu
│       └── notifications.py       # Windows toast notifications (WinRT)
└── tests/                         # 112 tests (pytest)
    ├── test_analyzer.py           # Recommendation parsing, report generation
    ├── test_classifier.py         # Activity classification (11 categories)
    ├── test_clipboard_monitor.py  # Clipboard event handling, redaction
    ├── test_file_watcher.py       # Ignore patterns, debouncing, start/stop
    ├── test_git_monitor.py        # Repo discovery, event dataclass
    ├── test_llm_client.py         # Provider config, chat, JSON parsing
    ├── test_notifications.py      # Toast notification dispatch
    ├── test_pattern_miner.py      # All 4 pattern detection algorithms
    ├── test_profile_builder.py    # Daily/weekly profiles, focus sessions
    ├── test_scheduler.py          # Cron jobs, event handlers, job listing
    ├── test_storage.py            # SQLite CRUD, sessions, purge
    ├── test_system_tray.py        # Icon creation, callbacks, lifecycle
    ├── test_terminal_logger.py    # History file parsing
    ├── test_vector_store.py       # ChromaDB add/search/count
    └── test_window_monitor.py     # Blocked apps, redaction, deduplication
```

## Running Tests

```powershell
# Run all tests with verbose output
uv run pytest tests/ -v

# Run a specific test file
uv run pytest tests/test_classifier.py -v

# Run tests matching a keyword
uv run pytest tests/ -v -k "pattern"

# Run with short traceback on failures
uv run pytest tests/ -v --tb=short
```

Current test suite: **114 passing**, 6 skipped (ChromaDB embedding tests on Python 3.14).

## Dependencies

### Core

| Package | Purpose |
| --- | --- |
| `psutil` | Process information for window monitoring |
| `watchdog` | File system event monitoring |
| `pygetwindow` | Window management utilities |
| `pyperclip` | Cross-platform clipboard access |
| `pystray` | System tray icon |
| `Pillow` | Icon image generation |
| `pydantic` | Configuration validation |
| `pyyaml` | YAML config parsing |
| `chromadb` | Vector database for semantic search |
| `openai` | LLM client (supports Ollama, OpenAI, Azure OpenAI) |
| `apscheduler` | Background job scheduling |
| `rich` | Terminal formatting and tables |

### Optional

| Group | Package | Purpose |
| --- | --- | --- |
| `agents` | `crewai` | Multi-agent orchestration framework |
| `dashboard` | `streamlit` | Web-based dashboard UI |
| `dev` | `pytest` | Test framework |
| `dev` | `ruff` | Linter and formatter |

## Privacy and Security

- **Local-first** — all data is stored in `data/` on your machine; nothing is sent to the cloud unless you configure an external LLM provider
- **Blocked apps** — password managers and other sensitive apps are excluded from observation via `observer.blocked_apps`
- **Title redaction** — window titles containing keywords matching `observer.redact_patterns` are replaced with `[REDACTED]`
- **Clipboard redaction** — clipboard content matching redaction patterns is not stored
- **Terminal command redaction** — commands containing passwords, tokens, API keys, or secrets are automatically excluded from logging
- **Content truncation** — clipboard content is capped at 500 characters
- **No screenshots** — only text metadata is captured (window titles, file paths, git messages, command history)
- **SQLite WAL mode** — database uses write-ahead logging for safe concurrent access
- **Data retention** — auto-purges activities older than `storage.retention_days`
- **Gitignored** — the `data/` directory and `config/settings.yaml` are excluded from version control

## Troubleshooting

| Issue | Solution |
| --- | --- |
| `amar-assist` not found | Activate the virtual environment: `.venv\Scripts\Activate.ps1` |
| Window monitor not capturing | Ensure you're on Windows 10/11; the monitor uses Win32 APIs |
| LLM analysis fails | Check that Ollama is running (`ollama serve`) or that API keys are set |
| ChromaDB import error on Python 3.14 | Known pydantic v1/v2 compatibility issue; semantic search features are unavailable |
| Dashboard won't start | Install Streamlit: `uv pip install -e ".[dashboard]"` |
| Toast notifications not showing | Requires Windows 10+; check `notifications.toast_notifications` in config |
| No activities recorded | Verify `observer.file_watch_directories` points to existing directories |

## License

Private project — not currently published under an open-source license.
