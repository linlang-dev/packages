# Lin Static Package Index (`lin-index`)

Official Cargo-Sparse-Index-style static package index for the [Lin programming language](https://github.com/mogud/lin), hosted on GitHub Pages at:

```text
https://mogud.github.io/lin-index
```

## Using Packages in `lin.toml`

```toml
[dependencies]
fast_log = "1.2.0"
# or latest:
# fast_log = "*"
```

You can override the default index URL per-package (`index = "..."` in `[package]`) or via environment variable (`LIN_INDEX_URL`).

## Index Layout

Package metadata files are stored as **JSON Lines (JSONL)** using Cargo Sparse Index bucketing:

| Package Name Length | Bucket Path | Example |
| --- | --- | --- |
| 1 char | `1/<name>` | `1/a` |
| 2 chars | `2/<name>` | `2/io` |
| 3 chars | `3/<first>/<name>` | `3/l/log` |
| 4+ chars | `<0..2>/<2..4>/<name>` | `fa/st/fast_log` |

Each line in the file is a single JSON object representing one published version:

```json
{"name":"fast_log","vers":"1.2.0","git":"https://github.com/example/fast_log.git","rev":"<full-commit-sha>","subdir":""}
```

## Publishing a Package

1. Fork this repository and add (or append to) the bucket file for your package name.
2. Open a Pull Request — CI automatically validates the bucket path, JSONL syntax, required fields, and duplicate versions.
3. Once merged into `main`, GitHub Pages publishes the updated index automatically.
