# Lin Static Package Index (`lin-index`)

Official static package index for the [Lin programming language](https://github.com/mogud/lin), hosted on GitHub Pages at:

```text
https://mogud.github.io/lin-index
```

All packages use **`owner/name` namespaces** to eliminate name squatting and same-name collisions across authors.

## Using Packages in `lin.toml`

```toml
[dependencies]
# Shorthand: automatically imports as `import log`
"alice/log" = "1.2.0"

# Package-level alias (when using two same-name packages from different authors):
bob_log = { pkg = "bob/log", version = "2.0.0" }
```

You can override the default index URL per-package (`index = "..."` in `[package]`) or via environment variable (`LIN_INDEX_URL`).

## Index Layout

Each package lives directly at `<owner>/<name>` as a **JSON Lines (JSONL)** file (one JSON object per published version):

```text
alice/log
mogud/http
```

Example line inside `alice/log`:

```json
{"name":"alice/log","vers":"1.2.0","git":"https://github.com/alice/log.git","rev":"<full-commit-sha>","subdir":""}
```

## Publishing a Package

1. Fork this repository and add (or append to) `<owner>/<name>`.
2. Open a Pull Request — CI automatically validates the `owner/name` path, JSONL syntax, required fields, and duplicate versions.
3. Once merged into `main`, GitHub Pages publishes the updated index automatically.
