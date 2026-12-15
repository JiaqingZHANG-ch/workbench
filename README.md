# Workbench

A personal dashboard I use every day as a master's student, with an AI assistant that can act on it.
Built for one user; the data stays local (SQLite and an Obsidian vault).

![I ask the assistant to move today's gym session to 6 pm; it edits the schedule and the day plan updates live](docs/demo/chat.gif)

*All screenshots use invented demo data (a fictional student).*

| Today | Week |
|---|---|
| ![Home page](docs/demo/home.png) | ![Week planner](docs/demo/week.png) |
| **Courses** | **Gym** |
| ![Revision progress per course](docs/demo/review.png) | ![Gym page](docs/demo/gym.png) |
| **Learning path** | **French** |
| ![AI and Python learning path](docs/demo/learn.png) | ![French speaking practice](docs/demo/french.png) |

<p align="center">
  <img src="docs/demo/phone-home.png" width="260" alt="Home on a phone">
  &nbsp;&nbsp;
  <img src="docs/demo/phone-week.png" width="260" alt="Week on a phone">
</p>

## What it does

- **Today and this week**: schedule of the day and of the week, editable by drag and drop.
- **Revision**: progress per course, chapter by chapter.
- **Gym**: training sessions with loads computed by rules (progression and deload).
- **Learning**: an AI learning path and a Python course with an AI tutor.
- **French**: corrections of my spoken French, reviewed on day 1, 3 and 7.
- **Chat assistant**: I write in plain language ("move my gym session to 6 pm") and it updates the schedule, revisions and training log itself, or searches my course notes (read-only).

## How it works

- **Tool calling**: the assistant calls Claude through the API (`tool_runner`, at most 10 steps) and is given plain Python functions as tools.
- **MCP server**: the same functions are exposed through an MCP server, so other assistants (e.g. Claude Code) work on the same data. It opens the main database read-only.
- **Memory**: a daily digest of the previous day; once a week the model proposes at most 3 habits as structured output (Pydantic), and the code keeps only those whose cited dates really exist in the history. Nothing is saved without my approval.
- **Prompt injection guard**: once a note has been read in a turn, writing to long-term memory is blocked for that turn. Private folders are excluded from note search.
- **Live page**: Server-Sent Events push changes to the page.

Stack: Python, FastAPI, SQLite, vanilla JavaScript, HTML/CSS, pytest (the model is replaced by a fake client in tests).

## Run it

```bash
uv sync
cp config.example.json data/config.json   # then point the paths to your own files
export ANTHROPIC_API_KEY=...              # only needed for the chat assistant
uv run python -m workbench                # http://127.0.0.1:8790
uv run pytest
```

## Checks

After changing a page, run `node tools/check_one_screen.mjs` (every page must fit one screen on desktop and phone).
After a big change, run `powershell -File tools/review.ps1 -Url http://127.0.0.1:<port>`: Bandit, Semgrep, pip-audit, gitleaks and axe accessibility (`tools/a11y_check.mjs`). It reports counts and locations only, and tells you how to install any missing tool. Record reviewed false positives with `# nosec Bxxx -- reason`, `.gitleaksignore`, or `KNOWN` in the a11y script.

## License

MIT
