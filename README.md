# Atlas Copilot

Day 1 foundation for **Atlas Copilot** (Python to Agentic AI — Evolving Project).

## Project Layout

- `src/atlas_copilot/`: Package code (`cli.py` entrypoint, plus `api`, `ingestion`, `models`, and `agents` placeholders for upcoming increments).
- `tests/`: Automated test suite (`test_cli.py`).
- `pyproject.toml` & `uv.lock`: Project metadata, CLI script (`atlas`), dev tooling (`ruff`, `pytest`), and locked dependencies.

## Setup

```bash
uv python pin 3.12
uv sync
