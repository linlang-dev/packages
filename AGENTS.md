# Agent Guidelines for `linlang-dev/packages`

For the full end-to-end Lin publishing and ecosystem workflow, install or read the [`lin-publish`](https://github.com/lin-community/skills/blob/main/skills/lin-publish/SKILL.md) skill (`npx skills add lin-community/skills`).

## Critical Rules for AI Agents

- **Never open a PR that modifies `.github/registry.json`, `index.json`, or `<owner>/<name>` package version files.** `Validate Index` CI rejects direct edits to generated catalog data and the allowlist.
- **Registration is Issue-only (once per repository):** Open an issue titled `Register <owner>/<name>` with body `https://github.com/<owner>/<name>`. Maintainers register packages via the `Sync packages` workflow (`gh workflow run sync.yml -R linlang-dev/packages -f register=<owner>/<name>`).
- **Tag format:** Packages must use unprefixed SemVer tags (`0.1.0`, not `v0.1.0`) matching `package.version` in root `lin.toml`, and `package.name` must match the lowercase GitHub repository name.
- **Immutability:** Never move or delete a published tag; moving/deleting tags freezes automatic indexing for that package.
- **Automatic `[pure]` flag:** Do not set `pure` manually in `lin.toml`. The indexer automatically marks a release `"pure": true` when non-test `.lin` files under `entry` use no `std.ffi` / `@Extern` / `@Link` and all transitive dependencies are pure.
- **Local verification:**
  ```sh
  python3 -B -m unittest discover -s .github -p 'test_*.py'
  python3 -B .github/index.py verify
  ```
