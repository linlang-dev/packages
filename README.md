# Lin Package Index (`lin-index`)

Official static package registry for the [Lin programming language](https://github.com/mogud/lin), powered by GitHub Pages — zero backend servers, zero databases, `owner/name` namespaces by design.

- **Web Portal & Index URL**: https://mogud.github.io/lin-index/
- **Lin Website**: https://mogud.github.io/lin/

> [阅读简体中文说明](#chinese)

---

## Using Packages in `lin.toml`

All packages use **`owner/name` namespaces** to eliminate name squatting and same-name collisions across authors:

```toml
[dependencies]
# Shorthand: automatically imports as `import log`
"alice/log" = "1.2.0"

# Same-name package from another author using a package-level alias:
bob_log = { pkg = "bob/log", version = "2.0.0" }
```

Override the default registry per-package (`index = "..."` in `[package]`) or globally via `LIN_INDEX_URL` (supports `https://`, `http://`, and local offline directories).

## Index Layout

Each package lives at `<owner>/<name>` as a **JSON Lines (JSONL)** file (one JSON object per published version):

```text
alice/log
mogud/http
```

Example entry inside `alice/log`:

```json
{"name":"alice/log","vers":"1.2.0","git":"https://github.com/alice/log.git","rev":"<full-commit-sha>","subdir":""}
```

## Publishing a Package

1. Fork [`mogud/lin-index`](https://github.com/mogud/lin-index).
2. Add or append your version line to `<owner>/<name>` (lowercase `[a-z0-9_-]`) and add/update its summary entry in `index.json`.
3. Open a Pull Request — CI automatically validates the `owner/name` path, JSONL syntax, required fields, and duplicate versions.
4. Once merged into `main`, GitHub Pages publishes the updated index automatically.

---

<a id="chinese"></a>

## Lin 静态包索引（`lin-index`）

[Lin 编程语言](https://github.com/mogud/lin) 官方纯静态包索引，基于 GitHub Pages 托管——零后端服务器、零数据库，原生采用 **`owner/name` 命名空间**。

- **索引门户与默认地址**：https://mogud.github.io/lin-index/
- **Lin 官网**：https://mogud.github.io/lin/

### 在 `lin.toml` 中使用

```toml
[dependencies]
# 简写：源码中自动以 `import log` 导入
"alice/log" = "1.2.0"

# 同时引入不同作者的同名库时，用包级别名区分：
bob_log = { pkg = "bob/log", version = "2.0.0" }
```

支持通过 `[package]` 中的 `index = "..."` 或环境变量 `LIN_INDEX_URL` 覆盖默认索引地址（兼容 `https://`、`http://` 以及企业内网本地离线目录）。

### 索引目录格式

每个包直接存放在 `<owner>/<name>` 路径下，采用 **JSON Lines (JSONL)** 格式（每行代表一个已发布版本）：

```json
{"name":"alice/log","vers":"1.2.0","git":"https://github.com/alice/log.git","rev":"<完整 commit SHA>","subdir":""}
```

### 发布新包

1. Fork [`mogud/lin-index`](https://github.com/mogud/lin-index)。
2. 新增或追加版本行到 `<owner>/<name>`（仅限小写字母、数字、`_`、`-`），并同步更新 `index.json` 中的摘要条目。
3. 提交 Pull Request —— CI 会自动校验路径格式、JSONL 语法、必填字段与重复版本。
4. 合并进 `main` 后，GitHub Pages 将自动发布生效。
