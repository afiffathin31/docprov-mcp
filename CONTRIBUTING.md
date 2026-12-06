# Contributing to docprov-mcp

Thank you for considering contributing to `docprov-mcp`!

## Development Setup

```bash
git clone https://github.com/afiffathin31/docprov-mcp.git
cd docprov-mcp
uv sync --extra dev
```

## Running Checks

Before opening a pull request, please make sure linting, tests, and package builds succeed:

```bash
uv run ruff check src tests
uv run pytest -v
uv build
```

## Pull Request Guidelines

- Keep changes focused and accompanied by deterministic unit tests in `tests/`.
- Preserve zero-external-API determinism in the core verification engine.
- Update `README.md` or `CHANGELOG.md` when adding user-facing CLI flags or MCP tools.
