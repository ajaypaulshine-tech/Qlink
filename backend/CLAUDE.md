# Claude Code instructions

The team rules are written once in `rules/*.md`. They are compiled into `AGENTS.md`
(the file Codex reads), which is imported below, so Claude Code and Codex follow
exactly the same rules. Follow them exactly; they override default behaviour.

To change a rule: edit `rules/NN-*.md`, then run `uv run python rules/build_agents_md.py`.

@AGENTS.md
