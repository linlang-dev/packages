# Lin package index

[Browse packages](https://linlang-dev.github.io/packages/) · [Lin](https://github.com/linlang-dev/lin) · [Protocol](PROTOCOL.md) · [简体中文](#chinese)

Lin uses one public GitHub repository per `owner/name`. GitHub Pages serves a searchable catalog and a small version file per package. Installing dependencies needs Git and curl. No registry account is required.

## Use a package

Lin ships with `core` for low-level primitives and `std` for cross-platform application APIs. [Grove](https://github.com/lin-community/grove) is the community's pure Lin extension library. Add it from a directory containing `lin.toml`.

```sh
lin search grove
lin info lin-community/grove
lin add lin-community/grove
```

Save this as `src/main.lin` and run `lin run` to print the date seven days from today in UTC.

```lin
import grove.datetime as dt

pub fun Main() -> I64 {
    let now = dt.DateTime.NowUtc()
    let next = now.AddDays(7)
    Println(next.FormatDate())
    0
}
```

`lin add` selects the highest stable release and writes a compatible requirement. Commit `lin.toml` and `lin.lock` together and ignore `.lin/`. Run `lin fetch` to restore dependencies, `lin tree` to see the dependency graph, `lin update` for compatible upgrades and `lin remove grove` to remove Grove.

### Install command-line tools

Packages with explicit `[[bin]]` targets list their commands in the catalog. Use `lin install owner/name` to install them all or `lin install owner/name --bin mytool` to select one. Use `lin install --list` and `lin uninstall mytool` to manage installed commands. These operations leave project dependencies unchanged.

## Publish a library

For a repository named `demo`, the root `lin.toml` can look like this.

```toml
[package]
name = "demo"
version = "0.1.0"
entry = "src"
description = "A small Lin library"
license = "Apache-2.0"
```

1. Use a public GitHub repository. Set `origin` to that repository. Commit a root `lin.toml` and the sources. The package name must equal the lowercase repository name. The description and license are optional. All dependencies must be available from the public index, including target-specific dependencies.
2. Run `lin publish --dry-run` from a clean checkout. This checks the manifest, Git state and tags, runs type checking and tests, and leaves tags untouched. Commit any resulting changes to `lin.lock` before publishing.
3. Run `lin publish` to repeat the checks and push only the version tag, for example `0.1.0`, using your Git credentials. If you already publish through CI, pushing that exact tag on the tested commit has the same effect.
4. **Once per repository**, follow the CLI link to [request registration](https://github.com/linlang-dev/packages/issues/new?title=Register%20owner%2Fname&body=https%3A%2F%2Fgithub.com%2Fowner%2Fname). A maintainer reviews the repository and registers it. Future releases only need new tags. Leave existing tags in place and publish fixes under a new version.

> **Using an AI coding assistant?** Install the [`lin-publish`](https://github.com/lin-community/skills/blob/main/skills/lin-publish/SKILL.md) skill (`npx skills add lin-community/skills`) so your agent follows the full `packages` + `awesome-lin` workflow automatically.

## Maintainers

After checking the request and confirming the repository's ownership and release, open [Sync packages](https://github.com/linlang-dev/packages/actions/workflows/sync.yml), choose **Run workflow** on `main`, and enter the reviewed `owner/name` in `register`. Leave the input empty for a full scan. The scheduled scan runs every 15 minutes, subject to GitHub queueing and availability. Scheduled workflows may be disabled after 60 days without repository activity.

The workflow reads GitHub metadata and tagged manifests. It never executes package code. Changed repository or owner IDs and moved or deleted tags freeze automatic additions for the affected package. Investigate the warning and verify ownership manually. PRs cannot edit generated version data or the allowlist. For a local read-only check use Python 3.11+ and an authenticated GitHub CLI.

```sh
python3 -B -m unittest discover -s .github -p 'test_*.py'
python3 -B .github/index.py verify
python3 -B .github/index.py sync --dry-run
```

<a id="chinese"></a>

## Lin 包索引

[浏览包](https://linlang-dev.github.io/packages/) · [Lin](https://github.com/linlang-dev/lin) · [索引协议](PROTOCOL.md#chinese)

每个包用 `owner/name` 标识，对应一个公开的 GitHub 仓库。GitHub Pages 提供可搜索的包目录和每个包的版本记录。安装远端依赖需要 Git 和 curl，无需单独注册账号。

### 使用依赖

Lin 自带的 `core` 提供底层原语，`std` 提供跨平台应用接口。[Grove](https://github.com/lin-community/grove) 是由社区独立维护的纯 Lin 扩展库。在包含 `lin.toml` 的项目目录里执行以下命令。

```sh
lin search grove
lin info lin-community/grove
lin add lin-community/grove
```

将以下代码保存为 `src/main.lin`，执行 `lin run` 即可输出 UTC 时区下七天后的日期。

```lin
import grove.datetime as dt

pub fun Main() -> I64 {
    let now = dt.DateTime.NowUtc()
    let next = now.AddDays(7)
    Println(next.FormatDate())
    0
}
```

`lin add` 默认选择最高稳定版并写入兼容约束。请将 `lin.toml` 和 `lin.lock` 一起提交，忽略 `.lin/`。用 `lin fetch` 恢复依赖，`lin tree` 查看依赖树，`lin update` 在约束内升级，`lin remove grove` 移除 Grove。

### 安装命令行工具

包索引展示通过 `[[bin]]` 显式声明的命令。执行 `lin install owner/name` 安装全部命令，或用 `lin install owner/name --bin mytool` 只安装其中一个。用 `lin install --list` 查看已安装的命令，`lin uninstall mytool` 按名称卸载。这些操作不会修改项目依赖。

### 发布与登记

以名为 `demo` 的仓库为例，根目录的 `lin.toml` 可以这样写。

```toml
[package]
name = "demo"
version = "0.1.0"
entry = "src"
description = "A small Lin library"
license = "Apache-2.0"
```

1. 将 `origin` 指向公开的 GitHub 仓库，提交根目录的 `lin.toml` 和源码。包名必须与仓库名的小写形式一致。描述和许可证可选。所有依赖，包括特定平台的依赖，都必须能从公共索引解析。
2. 确认工作区干净后执行 `lin publish --dry-run`。命令会检查清单、Git 状态和版本标签，执行类型检查和测试，不创建或推送标签。如果检查导致 `lin.lock` 变化，请在发布前提交这些改动。
3. 执行 `lin publish`。命令会再次检查，随后使用当前 Git 凭据，只推送与版本号同名的标签，例如 `0.1.0`。如果已有发布 CI，也可以直接为通过测试的提交推送同名标签。
4. **每个仓库只需登记一次**。按命令输出的链接[申请登记](https://github.com/linlang-dev/packages/issues/new?title=Register%20owner%2Fname&body=https%3A%2F%2Fgithub.com%2Fowner%2Fname)，由维护者审核并登记仓库。后续版本只需推送新标签。请保留已有标签，修复已发布版本时使用新版本号。

> **使用 AI 编程助手？** 可安装社区 [`lin-publish`](https://github.com/lin-community/skills/blob/main/skills/lin-publish/SKILL.md) 技能（`npx skills add lin-community/skills`），让 AI 自动理解并遵循 `packages` 与 `awesome-lin` 的完整发包与收录流程。

### 维护者操作

收到申请后，核实仓库归属和首次发布的版本。打开 [Sync packages](https://github.com/linlang-dev/packages/actions/workflows/sync.yml)，在 `main` 分支选择 **Run workflow**，将审核过的 `owner/name` 填入 `register`。留空会检查全部已登记包。定时任务每 15 分钟运行一次，实际时间受 GitHub 排队和服务可用性影响。仓库连续 60 天无活动时，GitHub 可能停用定时工作流。

同步只读取 GitHub 元数据和标签所指提交中的清单，不执行包代码。仓库或所有者的 ID 变化、历史标签被移动或删除时，工作流会暂停收录该包的新版本。请查看警告并人工核实归属。PR 不能直接修改登记表或生成的版本数据。

本地只读校验需要 Python 3.11 或更高版本，以及已登录的 GitHub CLI。

```sh
python3 -B -m unittest discover -s .github -p 'test_*.py'
python3 -B .github/index.py verify
python3 -B .github/index.py sync --dry-run
```
