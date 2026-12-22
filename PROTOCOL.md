# Lin static index protocol · lin-sparse-index-v1

[Package index](https://linlang-dev.github.io/packages/) · [Publication guide](README.md) · [简体中文](#chinese)

The index serves UTF-8 files over HTTPS. Clients can also select a local directory or an HTTP mirror. The registry is selected in order from the dependency's `registry`, the package's `index`, `LIN_INDEX_URL`, and finally `https://linlang-dev.github.io/packages`.

## Files and identity

- `config.json` contains `format` (`lin-sparse-index-v1`), the download root `dl`, and the source repository `api`.
- `index.json` contains a UTC `generated` date and a `packages` array for discovery. Each item has `name`, `vers`, `git` and optional display fields `description`, `description_zh` and `license`. The catalog selects the highest stable release. If only prereleases exist, it displays the highest prerelease, which must be requested explicitly.
- `<owner>/<name>` is the authoritative, append-only JSON Lines history of a package. Both components must match `[a-z0-9][a-z0-9_-]{0,63}` in full. The ID has exactly one slash. A valid example is [lin-community/uuid](https://linlang-dev.github.io/packages/lin-community/uuid).

```json
{"name":"lin-community/uuid","vers":"0.1.0","git":"https://github.com/lin-community/uuid.git","rev":"66d7ccf2b174f5c0b209a2a3dbfe1ee10a0e1cf8","subdir":""}
```

Each version is unique. `name` matches its path. `vers` is an unprefixed SemVer tag. `rev` is its full 40-character lowercase commit SHA, including for annotated tags. Official records use the canonical GitHub HTTPS clone URL and a root package. Optional display fields may also be stored on each release. An optional `deps` array may record the release's public dependencies (`{"name","pkg","req"}` plus optional `"target"`) so clients can solve transitive version graphs before checking out Git repositories. Other registries may specify a relative `subdir` within the checkout. A local directory mirror can supply `path` in place of `git` and `rev` for local sources. Path dependencies have no Git pin.

### Discovery metadata

- `indexed_at` is the UTC time when the selected version entered the index, formatted as `YYYY-MM-DDTHH:MM:SSZ`. The website sorts by this time, newest first, then by package ID. Missing times sort last. The catalog's `generated` date is independent of each package.
- `bins` is an optional array of unique command names in declaration order. Each `[[bin]]` in the tagged root `lin.toml` contributes its `name` or the package name when omitted. Names follow the component rule above and cannot be `lin`. Each `entry` defaults to the package entry and must stay inside the repository. An ordinary package entry alone does not imply an executable. The index reads declarations without building or running binaries.
- New records carry this metadata in JSONL. For older versions, the trusted sync recovers first-indexed times from index history and reads the pinned manifest once for the selected release. These additions stay in the catalog only. Clients can ignore both fields for dependency resolution.

## Selecting a version

Match against all records and pick the highest [SemVer precedence](https://semver.org/spec/v2.0.0.html) that satisfies the requirement. File order has no effect. For equal precedence, choose the lexicographically smallest full tag. Build metadata is part of an exact tag.

| Requirement | Matching stable versions |
| --- | --- |
| `1.2.3` | Exactly `1.2.3` |
| `^1.2.3` | `>=1.2.3` and `<2.0.0` |
| `^0.2.3` | `>=0.2.3` and `<0.3.0` |
| `^0.0.3` | `0.0.3` |
| `~1.2.3` | `>=1.2.3` and `<1.3.0` |
| `>=1.2.0, <2.0.0, !=1.3.0` | Compound AND range with exclusions (`>=`, `<=`, `>`, `<`, `=`, `!=`) |
| `^1.0.0 \|\| ^2.0.0` | OR union across major versions |
| `*` | All stable releases |

Prereleases match an exact prerelease tag or a range whose lower bound is a prerelease of the same major, minor and patch. A range starting at `1.2.3-rc.1` may select `1.2.3-rc.2` or a stable release in range. It excludes `1.2.4-rc.1`. The string `latest` is invalid.

```toml
[dependencies]
"alice/log" = "^1.2.0"
bob_log = { pkg = "bob/log", version = "~2.0.0" }
```

A dependency's import name defaults to the last component of its ID. Use an explicit alias for names that collide or cannot be Lin identifiers. Transitive public dependencies use the same registry. A shared import name must resolve to the same package and a version satisfying every use. Conflicting selections produce a diagnostic.

`lin.lock` records the import name, package ID, registry, requirement, selected version, Git source, subdirectory and commit. Fetching with matching pins skips the index. An explicit update resolves again and refuses a missing or rewritten pinned release.

## Official registration and publication

The maintained `.github/registry.json` records GitHub repository and owner IDs and curated display defaults. A reviewer uses the `register` input of the main-branch sync workflow for initial enrollment. Scheduled discovery only follows registered repositories. The workflow verifies the identities, existing tags, and the root `lin.toml` read by commit SHA before appending records. The manifest's name and version must match the repository and tag. Dependencies must resolve through the public index. The workflow never runs repository code.

A moved or deleted tag or changed identity suspends additions for that package. Previously published data remains intact. The workflow updates the catalog and requests a branch-based Pages build when necessary. PR validation rejects direct edits to generated data.

<a id="chinese"></a>

## 中文协议说明

索引由 UTF-8 静态文件组成。按依赖的 `registry`、包的 `index`、环境变量 `LIN_INDEX_URL`、默认地址 `https://linlang-dev.github.io/packages` 的顺序选择索引。支持 HTTPS、HTTP 和本地目录。

- `config.json` 记录协议标识、下载根地址和仓库位置。
- `index.json` 用于搜索与展示，包含生成日期和包列表。默认展示最高稳定版。仅有预发布版时展示最高预发布版，安装时需显式指定。
- 可选字段 `indexed_at` 记录该版本首次收录的 UTC 时间。网页按时间降序、包名升序排列，缺少时间的记录排在最后。它与目录的生成日期相互独立。
- 可选字段 `bins` 按 `[[bin]]` 的声明顺序列出命令名。省略 `name` 时使用包名，省略 `entry` 时使用包入口。命令名须符合包名规则、不可重复且不能是 `lin`。入口必须在仓库内。索引只读取声明，不从普通包入口推断命令，也不执行包代码。
- 新版本将这两项元数据写进 JSONL。历史版本通过索引提交记录和固定提交的清单补充当前展示信息，只更新目录，不重写原有 JSONL。这些字段不参与依赖解析。
- `owner/name` 保存只追加的 JSONL 版本记录。两个名称分别完整匹配 `[a-z0-9][a-z0-9_-]{0,63}`。每行的 `name` 必须等于文件路径，`vers` 必须唯一且符合 SemVer，不加 `v` 前缀。官方索引的 `git` 指向同名 GitHub 仓库，`rev` 固定到 40 位小写提交哈希，`subdir` 为空。可选展示字段包括 `description`、`description_zh` 和 `license`；可选 `deps` 数组记录该版本的公共依赖（`{"name","pkg","req"}` 及可选 `"target"`），供客户端在检出 Git 仓库前完成传递依赖回溯求解。自建索引可以指定仓库内的相对子目录，本地目录镜像还可单独使用 `path` 指向本地源码。

选择版本时使用上表中的规则，按 SemVer 优先级选择最高匹配版本，不依赖记录顺序。同优先级时选择完整标签字典序最小的一项。精确版本包括构建元数据。预发布版只匹配显式的精确标签，或下界含预发布标识且主、次、补丁号相同的区间。`*` 只选择稳定版，不接受 `latest`。

默认按包的短名导入。遇到重名或短名不是合法标识符时，请声明别名。传递依赖沿用同一索引。同一导入名必须解析到同一包且版本满足各引用的约束。冲突时编译器会给出诊断。

`lin.lock` 记录导入名、包 ID、索引、版本约束、选中版本、Git 来源、子目录及提交。匹配已有锁时跳过索引读取。主动更新时重新解析，拒绝已锁定版本消失或被改写。

首次登记由维护者审核并通过工作流记录仓库及所有者的数字 ID。自动同步只检查已登记仓库，按提交 SHA 读取根目录 `lin.toml`，核对包名、版本与公共索引依赖，不执行包代码。身份变化或历史标签被移动、删除时保留历史并暂停该包的新增收录。索引更新后由工作流请求构建 Pages。PR 不得直接改动登记表和生成文件。
