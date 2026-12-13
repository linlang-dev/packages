# Lin Static Package Index Protocol (`lin-sparse-index-v1`)

This document specifies the **`lin-sparse-index-v1`** static package index protocol implemented by the Lin compiler (`compiler/manifest/manifest.lin`) and hosted by [`mogud/lin-index`](https://github.com/mogud/lin-index).

> [阅读简体中文协议规范](#chinese)

---

## 1. Design Goals

- **Zero backend**: Served as plain static files over HTTPS, HTTP, or a local filesystem directory (air-gapped mirrors).
- **Zero name squatting**: Every package is identified by an `<owner>/<name>` namespace.
- **Fast sparse fetches**: The compiler fetches only the single small `<owner>/<name>` file for each declared dependency — never cloning the whole index.
- **Reproducible locks**: Resolved commits are pinned in the project's `lin.lock`.

## 2. Directory Layout

```text
<index-root>/
├── config.json          # Registry metadata & protocol version
├── index.json           # Optional catalog summary for web portal search
├── <owner>/
│   └── <name>           # JSON Lines (JSONL) version records (no extension)
```

### Naming Rules

- Both `<owner>` and `<name>` MUST match `^[a-z0-9][a-z0-9_-]{0,63}$`.
- Paths containing `..`, `\`, leading/trailing `/`, or more than one `/` MUST be rejected by clients.

## 3. `config.json`

Located at `<index-root>/config.json`:

```json
{
  "dl": "https://mogud.github.io/lin-index",
  "api": "https://github.com/mogud/lin-index",
  "format": "lin-sparse-index-v1"
}
```

## 4. Package Metadata File (`<owner>/<name>`)

Each line in `<owner>/<name>` is a single UTF-8 JSON object (JSONL) representing one published version:

```json
{"name":"alice/log","vers":"1.2.0","git":"https://github.com/alice/log.git","rev":"<40-char-commit-sha>","subdir":""}
```

| Field | Required | Description |
| --- | --- | --- |
| `name` | Yes | Canonical package ID, MUST equal `<owner>/<name>`. |
| `vers` | Yes | Version string (e.g. `"1.2.0"`). MUST be unique within the file. |
| `git` | Yes* | Git repository URL (*required unless `path` is provided for local mirrors). |
| `rev` | Recommended | Exact Git commit SHA to check out and record in `lin.lock`. |
| `subdir` | Optional | Subdirectory inside a monorepo containing the package's `lin.toml`. |
| `path` | Optional | Local filesystem path (for offline/corporate static indexes). |

## 5. Client Resolution & `lin.toml` Syntax

### Index URL Precedence

1. Per-dependency `registry` / `index` field in `lin.toml`
2. `[package]` `index = "..."` in `lin.toml`
3. `LIN_INDEX_URL` environment variable
4. Default: `https://mogud.github.io/lin-index`

### Dependency Declarations

```toml
[dependencies]
# Shorthand: local import name defaults to the segment after '/' (`import log`)
"alice/log" = "1.2.0"

# Explicit package-level alias (resolves same-name collisions across authors)
bob_log = { pkg = "bob/log", version = "2.0.0" }
```

### Version Matching (`v1`)

- Exact version (`"1.2.0"`): matches the entry with `vers == "1.2.0"`.
- Caret / tilde shorthand (`"^1.2.0"`, `"~1.2.0"`): strips leading `^`/`~` and matches `vers`.
- Latest (`"*"` or `"latest"`): selects the last valid JSONL entry in the file.

## 6. Web Catalog (`index.json`)

Optional summary file consumed by the static web portal (`index.html`):

```json
{
  "generated": "2026-12-13",
  "packages": [
    {
      "name": "alice/log",
      "vers": "1.2.0",
      "description": "Structured logging for Lin",
      "git": "https://github.com/alice/log.git"
    }
  ]
}
```

---

<a id="chinese"></a>

## Lin 静态包索引协议规范（`lin-sparse-index-v1`）

本文档定义由 Lin 编译器（`compiler/manifest/manifest.lin`）实现、并由 [`mogud/lin-index`](https://github.com/mogud/lin-index) 托管的 **`lin-sparse-index-v1`** 静态包索引协议。

### 1. 设计目标

- **零后端服务**：仅依赖纯静态文件，支持 HTTPS、HTTP 以及本地离线目录（企业内网镜像）。
- **零包名抢注**：所有包强制采用 `<owner>/<name>` 命名空间。
- **稀疏按需拉取**：编译器仅为工程实际声明的依赖请求对应的 `<owner>/<name>` 小文件，无需 clone 整个索引仓库。
- **可复现锁定**：解析出的精确 `rev` 自动写入项目 `lin.lock`。

### 2. 目录结构与命名规则

```text
<index-root>/
├── config.json          # 注册表元信息与协议版本
├── index.json           # 供网页门户搜索展示的包摘要目录（可选）
├── <owner>/
│   └── <name>           # JSON Lines (JSONL) 版本记录文件（无后缀）
```

- `<owner>` 与 `<name>` 均须满足 `^[a-z0-9][a-z0-9_-]{0,63}$`；
- 客户端必须拒绝包含 `..`、`\`、首尾 `/` 或多于一个 `/` 的非法路径。

### 3. 包元数据文件（`<owner>/<name>`）

每行一条 UTF-8 JSON 对象（JSONL），代表一个已发布版本：

```json
{"name":"alice/log","vers":"1.2.0","git":"https://github.com/alice/log.git","rev":"<完整 commit SHA>","subdir":""}
```

| 字段 | 是否必填 | 说明 |
| --- | --- | --- |
| `name` | 是 | 标准包标识，必须与 `<owner>/<name>` 路径一致。 |
| `vers` | 是 | 版本号（如 `"1.2.0"`），同一文件内不可重复。 |
| `git` | 是* | Git 仓库地址（离线本地镜像可用 `path` 替代）。 |
| `rev` | 推荐 | 精确 Git commit SHA，检出后锁定至 `lin.lock`。 |
| `subdir` | 可选 | Monorepo 中子包所在相对目录。 |
| `path` | 可选 | 本地离线路径（用于企业内网/离线静态索引）。 |

### 4. 客户端解析优先级与写法

索引地址按以下优先级生效：
1. 单条依赖中的 `registry` / `index` 字段
2. `lin.toml` 中 `[package]` 的 `index = "..."`
3. 环境变量 `LIN_INDEX_URL`
4. 默认官方地址：`https://mogud.github.io/lin-index`

`lin.toml` 支持两种声明方式：

```toml
[dependencies]
# 简写：默认以 `/` 后半段作为源码 import 名（`import log`）
"alice/log" = "1.2.0"

# 显式包级别名（解决不同作者同名库冲突，源码中 `import bob_log`）
bob_log = { pkg = "bob/log", version = "2.0.0" }
```

### 5. 版本匹配规则（v1）

- 精确版本（`"1.2.0"`）：匹配 `vers == "1.2.0"`；
- 前缀简写（`"^1.2.0"` / `"~1.2.0"`）：去除前导 `^`/`~` 后匹配对应版本；
- 最新版本（`"*"` / `"latest"`）：取文件末尾最后一条有效版本记录。
