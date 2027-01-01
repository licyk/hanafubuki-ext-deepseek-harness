# DeepSeek Harness for Hanafubuki

[中文](#安装与使用) · [English](#getting-started) · [Development](#development)

## 安装与使用

在 **设置 → 扩展** 安装[最新发行包](https://github.com/licyk/hanafubuki-ext-deepseek-harness/releases/latest)中的 `io.github.licyk.deepseek-harness-*.zip`，启用后新建 DeepSeek Harness 实例。需要 Hanafubuki `>=0.5.3`。托管实例会下载 Node.js 和 npm，也能指定已有 Node.js 组件。启动后在内嵌浏览器打开 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) 的 Web 界面。

### 选择版本

| 操作 | 实际行为 |
| --- | --- |
| 新装，dsh 留空 | 默认选择最新版本，包含预览版。关闭扩展设置中的「跟随测试版」后，只选择正式版 |
| 普通检查和更新 | 按「跟随测试版」设置检查新版本。未指定具体版本时，更新不会降级。可在版本列表中手动切换到指定版本 |
| 实例管理 → 版本 | 同一列表按版本从高到低显示正式版和预览版。可刷新，在停止后确认切换到确切版本 |
| Node.js 下拉框 | 初始为默认、`lts`、`latest`。默认值为空，行为与 `lts` 相同。后台加载后在原有选项下面显示完整目录和不可用原因 |
| 实例管理 → Node.js | 实测版本、dsh 的要求和当前选择策略；在列表中切换到确切版本，或通过右上角的「选择策略…」改为默认、`lts` 或 `latest`。切换托管运行时会保留当前 dsh 并重装依赖。外部 Node.js 和全局前缀只能查看 |
| 维护 → 重装 | 如新旧 dsh 所需 Node.js 范围互不相交，可一次指定两者。需要重新下载相同运行时时选中重建 Node.js 组件 |

`lts` 取当前平台有 npm 且符合目标 dsh 范围的最新 LTS。`latest` 从全部发布中选择，可能包含范围允许的预览版。可指定完整版本。已存的 Node.js 主版本仍可读取。旧 dsh 标签请改选具体版本或留空。失败后先刷新查看实际运行时，再重试。原有配置及缓存无需手工删除。

默认新建托管实例名称为 `DeepSeek Harness`，与类型产品名称一致；全局 npm 附加类型声明 `DeepSeek Harness (global npm install)`，现有实例名称不变。

### 配置隔离

**设置 → DeepSeek Harness → 使用实例独立的 DSH_HOME** 默认开启。它对所有托管实例生效，每个实例使用自己的 `<实例根目录>/dsh-home`。关闭时扩展不指定 `DSH_HOME`，沿用系统环境，未设置时由 dsh 使用默认目录 `~/.dsh`。`DSH_AGENTS_HOME` 仍为该实例的 `agents-home`。请重启服务并重新打开终端。开关不删除或搬迁文件。

**实例管理 → 配置** 显示生效路径并提供设置入口。启用隔离、实例已停止时，可在配置目录下方点击「复制缺失配置…」，确认后从 `~/.dsh` 和 `~/.agents` 补齐缺失文件。凭据和会话可能一同复制。跳过链接和已有文件，复制完成前请保持实例停止。每个托管实例有自己的 `core/.npmrc` 和 npm 前缀；npm 的下载缓存使用宿主共享缓存中该扩展的目录，旧宿主或全局前缀沿用各自的缓存配置。

**发现已有安装** 可附加原托管目录，也可附加同一 npm 全局前缀中已有的 dsh 和 Node.js。全局类型沿用用户环境，在其中切换 dsh 会修改用户的全局安装。扩展不替换该前缀的 Node.js。旧版误登记为普通实例的全局目录会被拒绝，请选择**仅删除记录**后重新扫描，务必保留文件。

### 下载源和排错

- 可在扩展设置调整 npm 注册表和 Node.js 镜像。使用完整 HTTP(S) 基地址，不能包含凭据、查询或片段。默认使用 [npm](https://registry.npmjs.org/@deepseek-ai%2Fdsh) 和 [Node.js](https://nodejs.org/dist/index.json)。自定义源可能由后端直接访问，请仅填可信地址。
- 列表不可用时检查来源并使用右上角的刷新。旧列表可能来自缓存。安装前根据目标平台核对 `SHASUMS256.txt`，再检查 Node.js、npm 和 dsh 版本。Linux musl 用户需选择提供匹配包的镜像。
- 终端中 `dsh web` 输出的启动地址已去掉查询和片段。顶部栏的外部浏览器按钮使用本次启动时 dsh 提供的完整登录地址，标签页菜单仍打开当前页面。请勿分享带令牌的地址。

## Getting started

Install the ZIP from [Releases](https://github.com/licyk/hanafubuki-ext-deepseek-harness/releases/latest) under Settings → Extensions and enable it in Hanafubuki `>=0.5.3`. Create a **DeepSeek Harness** instance; the default instance name is DeepSeek Harness. The extension has its own early sidebar entry under Settings. Start it to open the Web UI inside Hanafubuki.

- **Versions** lists all npm releases together. An empty `version` selects the latest release, including previews by default. Turn off preview tracking in extension settings to follow stable releases only. Automatic updates never downgrade a newer installation. Replace any old dist-tag in Maintenance. Stop the instance before switching versions.
- **Node.js** shows the actual runtime, the dsh engine requirement and the current selection, with the version list below it: switch to an exact release there, or open **Selection…** in the header to follow the default, `lts` or `latest`. Default (empty) and `lts` select the newest compatible LTS. `latest` considers the entire compatible index, including eligible previews. A runtime change pins your installed dsh and reinstalls its dependencies. Change both under Maintenance if their engine ranges do not overlap. Explicitly select Node.js for recreation to redownload it. External runtimes are read-only.
- **Configuration** shows directories, links to extension settings and offers an in-page confirmation to copy only missing files from `~/.dsh` and `~/.agents`. These may contain credentials and sessions. The action skips links and requires an isolated instance. Keep the instance stopped until copying finishes. The isolation switch defaults on and sets `DSH_HOME` to each managed instance's own `dsh-home`. Turning it off leaves the inherited environment intact. `DSH_AGENTS_HOME` still points to `agents-home`. Restart and open a fresh terminal. Existing files stay in place.

The toolbar opens the login URL reported by dsh for this launch. The tab menu opens the current page. Keep login URLs private.

### Storage and discovery

| Type | Root and programs | Ownership |
| --- | --- | --- |
| `io.github.licyk.deepseek-harness:dsh` | `core/node_modules/@deepseek-ai/dsh/package.json` and `node/` under the instance root | Managed npm prefix, cache and user configuration. An external Node.js component keeps its files |
| `io.github.licyk.deepseek-harness:dsh-global` on Unix | `bin/node` and `lib/node_modules/@deepseek-ai/dsh/package.json` | Attached global npm prefix, user configuration |
| `dsh-global` on Windows | `node.exe`, `node_modules/npm/package.json` and `node_modules/@deepseek-ai/dsh/package.json` | Attached global npm prefix, user configuration |

Discovery requires real files within the same prefix. Linked programs and split global prefixes will not match. Switching a global release changes the user's dsh via the prefix's own npm. For a global prefix mistakenly recorded as managed by an older release, choose **Delete record only** and rescan. Keep every file.

The host launches `launcher/launch.py` on its managed Python. `start-dsh.mjs` runs dsh in the selected Node process. The scoped `open` hook passes the login URL through a temporary channel to the desktop broker. When no opener runs, the intercepted URL line is used after five seconds. The terminal copy omits login parameters. Do not share session URLs.

### Version policy

[npm](https://docs.npmjs.com/cli/v11/configuring-npm/package-json/) uses [node-semver](https://github.com/npm/node-semver). `backend/npm/semver.py` wraps the [Python port](https://pypi.org/project/node-semver/) so the wizard works before Node is installed. It retains the exact registry key, compares [SemVer 2](https://semver.org/spec/v2.0.0.html) precedence, classifies any prerelease identifier as preview and tests `engines.node` using npm range syntax. Movable [dist-tags](https://docs.npmjs.com/cli/v11/commands/npm-dist-tag/) never decide stability.

The Python package analyzer uses different ordering. The following are regression cases from a comparison against npm semver 7.8.4.

| Left and right | npm | sd-webui-all-in-one Version.parse | CommonVersionComparison |
| --- | --- | --- | --- |
| `1.2.3-1` vs `1.2.3` | lower | higher | lower |
| `1.2.3-foo-bar` vs `1.2.3-foo.bar` | higher | invalid | equal |
| `1.2.3+1` vs `1.2.3+2` | equal | lower | equal |

The Node.js selector follows the [fnm](https://github.com/Schniz/fnm) index approach. It matches the OS, CPU, libc, npm and selected package range before pinning an archive and SHA-256. The installed marker `core/hanafubuki-install.txt` records the request and verified versions. The page probes the runtime independently. Set the npm registry or Node mirror under extension settings, using only trusted HTTP(S) base URLs. A custom mirror outside the host's allowed network list is fetched directly by the backend. Refresh to bypass the catalog cache.

## Development (extension system v2)

The native Vue ESM uses the host's actual shared Vue and UI runtime, registers both instance types using the Python v2 Host Bridge, and contributes overview, Versions, Node.js, Configuration and Settings. The provider HTTP contract has a per-process loopback capability (the released host sends no bearer to provider hooks); native RPC separately requires the Host Bridge bearer and checks the actual extension loopback URL. Catalogues use direct HTTP honoring host proxy mode. The managed npm cache is shared across DSH instances under this extension's private data, not the removed host `cache.path`. `DSH_HOME` is compiled into the registered owned descriptor when isolation is enabled; changing preferences re-registers the descriptor without migrating files. The attached global prefix keeps the user's npm configuration and DSH home.

Configuration import is dispatched through the host 0.5.3 exclusive instance operation (`copy-user-home`). An explicit confirmation and a fresh identity, revision and launch-state check guard dispatch; the provider rechecks the authoritative instance under the host lease before copying **only missing** files. The host owns the operation and cancellation; the Configuration page also exposes Cancel while an import runs (correlates the active host task ID through a read-only authenticated RPC, then uses the host cancellation API). An interrupted import retains completed files and removes its own incomplete file. A bounded copy attempts to finish within the host HTTP deadline; retrying only copies files still missing. It never imports into an attached global prefix. No credentials or file contents are logged.

Use the official SDK 0.5.3 for release builds. Its Vite integration rewrites host imports to the shared renderer runtime; the extension does not duplicate Vue or implement a second runtime plugin.

```sh
python -m pip install -r requirements.txt pytest ruff jsonschema
npm ci --no-bin-links --prefix web
bun run --cwd web test
bun run --cwd web build
bun run --cwd web test:bundle
python -m pytest -q
ruff check .
python scripts/package.py --out release
python scripts/release.py verify --directory release --tag v0.9.0
```

Launcher integration tests use a checkout of `sd-webui-all-in-one` at `1ccc0b2fca460a5d6a9f1eded9daaa756806a0c6` (`SD_WEBUI_ALL_IN_ONE_PATH`). Mocked tests do not install or launch real dsh, read actual user configuration, or download Node/model weights. `HFX_NETWORK_TESTS=1` opts into public catalogue read tests. Tag-triggered release checks all three platforms and publishes the tested Linux build with the usual `latest.json`.
