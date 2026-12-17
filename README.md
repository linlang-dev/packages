# Lin package index

[Browse packages](https://mogud.github.io/lin-index/) · [Lin](https://github.com/mogud/lin) · [Protocol](PROTOCOL.md) · [简体中文](#chinese)

Lin uses one public GitHub repository per `owner/name`. GitHub Pages serves a searchable catalog and a small version file per package. Installing dependencies needs Git and curl. No registry account is required.

## Use a package

These commands are available in Lin 0.12.0-dev. Run them from a project with a `lin.toml`.

```sh
lin search uuid
lin info mogud/uuid
lin add mogud/uuid
lin fetch
lin update
lin remove uuid
```

`lin add` picks the highest stable release and writes a caret requirement. For an exact version and a different import name, use `lin add mogud/uuid --version 0.1.0 --as ids`. Commit `lin.lock` and ignore `.lin/`. A matching lock lets `lin fetch` skip the registry. Run `lin update` to select newer compatible releases.

You can also edit the root dependency table directly and run `lin fetch`.

```toml
[dependencies]
"mogud/uuid" = "0.1.0"
```

## Publish a library

1. Use a public GitHub repository. Set `origin` to that repository. Commit a root `lin.toml` and the sources. The package name must equal the lowercase repository name. The description and license are optional. All dependencies must be available from the public index, including target-specific dependencies.
2. Run `lin publish --dry-run` from a clean checkout. This checks the manifest, Git state and tags, runs type checking and tests, and leaves tags untouched. Commit any resulting changes to `lin.lock` before publishing.
3. Run `lin publish`. It uses your Git credentials to push just the version tag, for example `0.1.0`. If you already publish through CI, pushing that exact tag on the tested commit has the same effect.
4. **Once per repository**, follow the CLI link to [request registration](https://github.com/mogud/lin-index/issues/new?title=Register%20owner%2Fname&body=https%3A%2F%2Fgithub.com%2Fowner%2Fname). A maintainer reviews the repository and registers it. Future releases only need new tags. Leave existing tags in place and publish fixes under a new version.

```toml
[package]
name = "demo"
version = "0.1.0"
entry = "src"
description = "A small Lin library"
license = "Apache-2.0"
```

## Maintainers

After checking the request and confirming the repository's ownership and release, open [Sync packages](https://github.com/mogud/lin-index/actions/workflows/sync.yml), choose **Run workflow** on `main`, and enter the reviewed `owner/name` in `register`. Leave the input empty for a full scan. The scheduled scan runs every 15 minutes, subject to GitHub queueing and availability. Scheduled workflows may be disabled after 60 days without repository activity.

The workflow reads GitHub metadata and tagged manifests. It never executes package code. Changed repository or owner IDs and moved or deleted tags freeze automatic additions for the affected package. Investigate the warning and verify ownership manually. PRs cannot edit generated version data or the allowlist. For a local read-only check use Python 3.11+ and an authenticated GitHub CLI.

```sh
python3 -B -m unittest discover -s .github -p 'test_*.py'
python3 -B .github/index.py verify
python3 -B .github/index.py sync --dry-run
```

<a id="chinese"></a>

## Lin 包索引

[浏览包](https://mogud.github.io/lin-index/) · [索引协议](PROTOCOL.md#chinese)

每个包对应一个公开 GitHub 仓库，用 `owner/name` 标识。访问远端包需要 Git 和 curl，无需单独的注册表账号。

### 使用依赖

开发版 0.12.0-dev 支持在包含 `lin.toml` 的项目中执行以下命令。

```sh
lin search uuid
lin info mogud/uuid
lin add mogud/uuid
lin fetch
lin update
lin remove uuid
```

`lin add` 默认选择最高稳定版，写入 `^` 兼容约束。需要精确版本或别名时可用 `lin add mogud/uuid --version 0.1.0 --as ids`。也可以在 `[dependencies]` 下写入 `"mogud/uuid" = "0.1.0"` 并执行 `lin fetch`。将 `lin.lock` 提交到版本库，忽略 `.lin/`。锁匹配时 `lin fetch` 无需读取索引，`lin update` 会在约束内更新版本。

### 发布与登记

1. 将 `origin` 指向公开的 GitHub 仓库。在仓库根目录提交上例中的 `lin.toml` 和源码。包名使用仓库名的小写形式。描述和许可证可选。所有依赖，包括特定平台的依赖，都要能从公共索引解析。
2. 保持工作区干净，执行 `lin publish --dry-run`。命令检查清单、Git 状态与版本标签，并执行类型检查和测试，不创建或推送标签。如果检查生成了 `lin.lock` 改动，请先提交。
3. 执行 `lin publish`，使用当前 Git 凭据推送与版本号同名的标签，例如 `0.1.0`。已有 CI 也可以直接给通过验证的提交打同样的标签。
4. 每个仓库只需按命令输出的链接[申请登记](https://github.com/mogud/lin-index/issues/new?title=Register%20owner%2Fname&body=https%3A%2F%2Fgithub.com%2Fowner%2Fname)一次。审核通过后，后续版本只需推送新标签。已发布的版本固定到原提交，修复请发新版本。

维护者核实仓库归属和首次发布后，在 [Sync packages](https://github.com/mogud/lin-index/actions/workflows/sync.yml) 的 `main` 分支运行工作流，在 `register` 填写审核过的 `owner/name`。留空会检查全部已登记包。计划每 15 分钟运行，排队和 Pages 部署可能延后。仓库连续 60 天无活动时，GitHub 可能停用定时工作流。

同步只读取元数据与标签提交中的清单，不运行包代码。仓库或所有者 ID 变化、历史标签被移动或删除时，暂停该包的新版本收录，交由维护者核实。请勿通过 PR 修改登记表或生成的版本文件。
