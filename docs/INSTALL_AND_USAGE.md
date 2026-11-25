# EngNet 安装与使用教程

> **产品名已改为 EngNet**（V11.96 起）。但**安装包与程序文件名仍是 `EtymologyRAG-*`** —— 那是内部标识，改了会让老用户的数据目录失联，所以刻意不动。看到 `EtymologyRAG` 字样不用疑惑。

> 适用版本 **V11.96**（2026-10-22）· 目标系统 **Windows 10 1809+ / 11 x64**
> 本文是**用户向**教程：从拿到文件到第一次查词，再到出问题怎么自救。
> 打包/签名/商店发行的细节在 `docs/MSIX_PACKAGING.md`，源码与开发流程在 `README.md`。
> **完全没碰过命令行**、或者要一步一步教别人装 → 看 [`MSIX_INSTALL_WALKTHROUGH.md`](MSIX_INSTALL_WALKTHROUGH.md)：
> 它以"安装包在 `D:\RAG`"为例，先解释路径/终端/证书是什么，再给两条**全程点鼠标**的路线，
> 以及只有两句的命令行路线（每句逐字拆、不用 `cd`、按报错原话查表）。

---

## 0. 三条安装路线，先选一条

| 路线 | 你要装的文件 | 体积 | 需要管理员 | 需要开发者模式 | 什么时候用 |
|---|---|---|---|---|---|
| **A. MSIX（词库进包）** | `EtymologyRAG_11.132.0.0_x64-withdata.msix` | **891.5 MiB** | 要（装自签证书那一步） | 不要 | **推荐 / 商店渠道同款**，一次装完就能用 |
| B. Inno 两个 exe | `EtymologyRAG-Setup-11.132.0.0.exe` + `EtymologyRAG-Data-2026.11.exe` | 16.5 MiB + 832.9 MiB | 不要 | 不要 | 官网下载、公司电脑不给管理员 |
| C. 源码 | 仓库 + 自备词库 | 仓库 + 4.57 GiB 词库 | 不要 | 不要 | 开发 / 改代码 |

三条路线**同一份程序、同一份词库**，功能完全一样，区别只在「装到哪、谁签名、怎么卸载」。
装完都是**本机起一个只监听 127.0.0.1 的服务 + 自动开浏览器**，不联网也能用。

> **C 盘放不下？只有 B 能做到。** MSIX 的安装位置由 Windows 决定（`C:\Program Files\WindowsApps\`），
> 包清单里没有「选择目录」这种选项，开发者改不了；所以 A 的 4.57 GB 一定落在 C 盘。
> 走 B，把程序装到 `D:\RAG`，词库会自动跟着装到 `D:\RAG\data`（详见 §2 第一条）。

---

## 1. 路线 A：MSIX（推荐）

### 1.1 装之前确认三件事

1. **系统**：Windows 10 1809（`10.0.17763`）或更高。低于这个版本会被程序当场拒掉（退出码 5），
   而不是装上一个「双击闪退」的包。
2. **管理员权限**：自签证书的公钥要写进**机器级**证书库（`本地计算机\受信任人`），普通用户写不进去。
3. **磁盘**：装完约占 **4.6 GiB**（891.6 MiB 的包解开后 ≈ 4.57 GiB 词库 + 28 MB 程序）。

### 1.2 一条命令（推荐）

以**管理员身份**打开 PowerShell，在仓库根目录：

```powershell
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1
```

这个脚本只做两件事：

1. 把 `build\windows\_work\msix\devcert\EtymologyRAG-dev.cer`（**只有公钥**，私钥留在当前用户证书库里）
   装进 `本地计算机\受信任人`；
2. `Add-AppxPackage` 装 `build\windows\_out\msix` 下**最新的已签名包**——现在就是那个 `-withdata`。

要指定装哪个包：

```powershell
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1 `
  -Package build\windows\_out\msix\EtymologyRAG_11.132.0.0_x64-withdata.msix
```

⚠️ **别直接双击 `.msix`**。自签包双击只会得到「此应用包未受信任」——不是包坏了，
是这张证书还没进受信任人（`docs/MSIX_PACKAGING.md` §3）。正式证书签的包双击就行。

### 1.3 不想用脚本：手动三步

```powershell
# ① 信任公钥（需要管理员，只需做一次，之后升级包不用再做）
Import-Certificate -FilePath build\windows\_work\msix\devcert\EtymologyRAG-dev.cer `
  -CertStoreLocation Cert:\LocalMachine\TrustedPeople

# ② 装包
Add-AppxPackage -Path build\windows\_out\msix\EtymologyRAG_11.132.0.0_x64-withdata.msix

# ③ 确认装上了（应该看到 Name / Version 11.132.0.0 / 一个 WindowsApps 下的路径）
Get-AppxPackage EtymologyRAG.Desktop | Select-Object Name, Version, InstallLocation
```

### 1.4 另一条路：开发人员模式 + 未签名包

不想往证书库里塞自签证书，可以改开「开发人员模式」（设置 → 系统 → 开发者选项），
但**未签名的包要先自己打一个**（一个 900 MB 的包重打约 5 分钟）：

```bat
venv\Scripts\python.exe build\windows\make_msix.py --with-data --no-sign
```

产物名会带 `-unsigned`（防止被当成可发布件），然后：

```powershell
Add-AppxPackage -AllowUnsigned -Path build\windows\_out\msix\EtymologyRAG_11.132.0.0_x64-withdata-unsigned.msix
```

开发人员模式是**机器级**开关，开它同样需要管理员。两条路二选一，别都做。

### 1.5 启动

三种启动方式，效果一样：

- 开始菜单搜 **EtymologyRAG**，点图标；
- 任意终端里敲 `EtymologyRAG.exe`（包里注册了命令别名 `appExecutionAlias`）；
- 开始菜单 → 右键 → 固定到任务栏，以后一键开。

启动后**默认浏览器会自动打开** `http://127.0.0.1:5099/`，端口从 5099 起往 5199 找空闲的。
**已经有一份在跑的时候再点一次图标，不会起第二份**，而是直接把浏览器送到那一份。
想手动控制：`EtymologyRAG.exe --port 5100`、`EtymologyRAG.exe --no-browser`。

### 1.6 自检：装完第一件事

```powershell
EtymologyRAG.exe --selftest
```

⚠️ **这是 GUI 版（无控制台）：输出不进终端。** 它写在自己的日志里：

```powershell
Get-Content "$env:LOCALAPPDATA\EtymologyRAG\logs\console.log" -Tail 40
```

（日志在 `%LOCALAPPDATA%\EtymologyRAG\logs\console.log`，超过 10 MB 滚成 `console.log.1`。
也可以试着重定向 `EtymologyRAG.exe --selftest > selftest.txt 2>&1`，能出文件就看文件。）

`-withdata` 包装好后，日志里这几行是验收标准：

```
data_dir(env)              ...\EtymologyRAG\data
frozen                     True
data_root                  ...\EtymologyRAG\data
data_source                found
data_candidates            ...\EtymologyRAG\data | %LOCALAPPDATA%\EtymologyRAG\data | ...
data_version               2026.11
data_integrity             ok(9/9, 4.57 GB, data=2026.11)
data_db_present            9/9
DATA_DIR_OK                OK
```

看四行就够：

| 行 | 正常值 | 不正常说明什么 |
|---|---|---|
| `data_source` | `found` | `default-packaged` = **一个词库都没找到**，程序会用用户目录兜底并弹窗 |
| `data_candidates` | 第一项是**程序目录**下的 `data` | 第一项指向 `%LOCALAPPDATA%` = 装的是不带词库的那个包 |
| `data_integrity` | `ok(9/9, 4.57 GB, data=2026.11)` | `missing` 少库 / `truncated` 短了一截 / `size` 大小不对 |
| `DATA_DIR_OK` | `OK` | `FAIL` 同时看 `main_db_exists` 与 `data_root_inside_internal` |

想要更强的一致性验证（不只比字节数，还算 9 个库的 sha256，4.56 GB 约 96 秒）：

```powershell
EtymologyRAG.exe --selftest --deep
```

退出码也有含义（给脚本用）：`0` 正常 · `4` 词库没装 · `5` 系统版本过低 · `6` 词库装了但缺/截断。

### 1.7 卸载

```powershell
Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage
```

词库在包内 → **那 4.57 GiB 跟着一起走**。这正是「词库进包」换来的实际好处：
旧的「程序进包、词库另装」装法，卸载后 `%LOCALAPPDATA%\EtymologyRAG\data` 会剩 4.57 GiB 在那。

### 1.8 撤销信任（可选，不卸载也可以做）

```powershell
Get-ChildItem Cert:\LocalMachine\TrustedPeople |
  Where-Object Subject -like '*EtymologyRAG*' | Remove-Item
```

撤销后**已装好的程序照常能跑**，但下次装/升级包前得重新信任一次。

---

## 2. 路线 B：两个 exe（Inno）

两个包**先装哪个都行**（词库包从 V11.85 起不再检查程序在不在，所以 MSIX 用户也能单独补词库）。

> ⚠️ **但只有 ② 是不够的。** ② 是**纯词库包**：它只放 9 个数据库文件，**不装程序本体、不建桌面快捷方式、开始菜单里也不会出现任何东西**。只装 ② 的现象是 —— 「装完了，哪儿都找不到，也没有图标」。看到这个现象不是被拦截，是 ① 还没装。

```text
① EtymologyRAG-Setup-11.132.0.0.exe   →  程序，默认 %LOCALAPPDATA%\Programs\EtymologyRAG（不要管理员）
                                         有「浏览」按钮，可以改成 D:\RAG 等任意目录
② EtymologyRAG-Data-2026.11.exe      →  9 个库，默认 %LOCALAPPDATA%\EtymologyRAG\data
                                         若①装在自定义目录，词库会自动跟着装到 <程序目录>\data
```

- **不想占 C 盘**：① 的安装向导第二步能选目录，选 `D:\RAG`；接着跑②，它会读①装在哪，
  把 4.57 GB 词库也放到 `D:\RAG\data`。这样 C 盘只剩几十 MB 的配置与日志。
  两个前提：**先装①再装②**（② 要读①的安装位置），以及①选的**不是**默认的
  `%LOCALAPPDATA%\Programs\` 下（默认装法保持老行为，免得老用户升级时被搬走 4.57 GB）。
- **已经在旧位置装过词库的用户**：② 发现 `%LOCALAPPDATA%\EtymologyRAG\data` 里已有主库就**原地升级**、
  不会复制第二份。真想搬盘，先卸词库包（选「删除词库」）→ 再按上面的顺序重装。
- **没有代码签名** → 首次运行会被 SmartScreen 拦一次：点「更多信息 → 仍要运行」。这是现实，不是 bug。
- 启动：开始菜单 **EngNet**（V11.93 起改名；程序文件名仍是 `EtymologyRAG.exe`），或安装时选的那个目录下的 `EtymologyRAG.exe`。
- 自检同 §1.6，把命令换成上面那个完整路径（也可以先 `cd` 到那个目录再敲 `EtymologyRAG.exe --selftest`）。
- 卸载：程序包**不碰**词库；词库包卸载时**会问你**，只删 `{app}\data`
  （`{app}` 就是②装到的那个目录）。
  想彻底删干净：卸程序 → 卸词库包 → 手动删 `%LOCALAPPDATA%\EtymologyRAG`（单词本、日志、AI 配置都在这）。

---

## 3. 路线 C：源码

```bat
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe web_service\launcher.py
```

词库放 `data\`（9 个库的结构见 `README.md` §2），或 `--data-dir D:\somewhere` 指过去。
源码模式下有真控制台，`--selftest` 直接打在屏幕上，不用看日志文件。

---

## 4. 第一次打开：界面在哪

左侧是这个页面唯一的输入框：**「输入单词，比如：biology」**，回车或点放大镜。

主栏（每个词的结构都一样，从上往下读）：

| 区块 | 内容 |
|---|---|
| 📖 释义 | 各词性下的中文释义 |
| 💬 例句 | 真实语料例句（带条数） |
| 🌱 词源 | 词源链：从哪门语言、经过什么形态、什么时候进英语 |
| 📐 程度级阶 | 这个词在「小—大」这类量级上的位置与同阶词 |
| 🔬 构词法分析 | 前缀 / 词根 / 后缀拆分与各自含义 |
| 🌳 词族 | 同根词族（含词频） |
| 🔗 关系词 | 近义 / 反义 / 上下位 / 部分—整体，可切「按类别」「按来源」两种视图 |
| 知识图谱 | 点关系词节点进去，看这个词的语义邻域 |

右栏：**🕐 搜索历史** / **📚 单词本**（复习、今日计划、导入词表、多端同步、测验 / 填空 / Anki 导出、学习报告）。
右上角还有 **AI 设置** 与 **帮助**。

---

## 5. 用 `biology` 走一遍（5 分钟上手）

1. 搜 `biology` → 释义、音标、点喇叭听发音（发音走本机引擎，不需要联网）。
2. 看 **🌱 词源**：`bio-`（生命）+ `-logy`（学科）是怎么拼起来的、各自从希腊语哪一路来。
3. 看 **🔬 构词法分析**：两个部件的含义、能产性、同部件的其他词。
4. 看 **🌳 词族**：同根词一起摊开，顺带看词频，判断哪些值得先记。
5. 看 **🔗 关系词**：切到「按类别」看分组，切到「按来源」看每个词出自哪个库；
   点任一节点进 **知识图谱**，这就是「一个词牵出一片词」的地方。
6. 点 **加入单词本** → 右栏 **今日计划** 会自动排进复习队列 →
   复习时点 😊（记得）/ 😐（模糊），排期自动往后推；再用 **测验 / 填空** 自测一遍。
7. **AI（可选，默认关）**：右上「AI 设置」里选
   `off`（默认，一个模型都不调）· `local`（本机 Ollama）· `online`（OpenAI 兼容接口）· `auto`（有本地用本地）。
   不选也能用——查词、词源、词族、搭配全都是本地词库算的，AI 只是额外做深度分析。
   在线模式的 Key 只存在**服务端**（`ai.json` / 环境变量 / 命令行），前端拿不到。

---

## 6. 出问题怎么查

| 症状 | 多半是什么 | 怎么办 |
|---|---|---|
| 双击 `.msix` → 「此应用包未受信任」 | 自签证书没进受信任人 | §1.2 跑一次脚本，或 §1.3 手动导入 |
| 装完点图标没反应 / 闪一下没了 | 启动期崩溃，遗言在日志里 | 看 `%LOCALAPPDATA%\EtymologyRAG\logs\console.log` 最后 40 行；还找不到就看事件查看器 → `AppxDeployment-Server` |
| 弹窗「词库未安装」 | 一个候选目录都没有主库 | `--selftest` 看 `data_candidates` 三行；`-withdata` 的包不该出现这条 |
| 查询接口 503 / 页面说没有词库 | 同上 | 同上；源码模式下 503 也可能是翻译未命中（那是故意的，不拿英文冒充译文） |
| 装的是 18.5 MiB 那个 `-x64.msix` | 它**不含词库** | 补装词库包 `EtymologyRAG-Data-2026.11.exe`，或改装 `-withdata` |
| `data_integrity` 报 `truncated` / `missing` | 词库拷坏了 / 被杀软截断 | 重装词库（或重装 `-withdata` 包）；磁盘满也会这样 |
| 端口被占 | 5099 被别的程序用了 | 程序会自动往后扫到 5199；也可 `--port 5100` |
| 断网 | 页面照常（Vue/Cytoscape 是包内固定副本） | 只有 `AI 在线模式` 不可用，改用 `local` 或 `off` |
| 单词本「不见了」 | 换了装法，用户数据跟着换位置了 | 用户数据在 `%LOCALAPPDATA%\EtymologyRAG\`；MSIX 下由系统重定向到包自己的 `LocalCache`（见 §8） |
| 卸载后磁盘没回来 | 卸的是程序、词库在用户目录 | 见 §2 最后一条，手动删 `%LOCALAPPDATA%\EtymologyRAG` |

**报障时请贴这 8 行**（都在 `console.log` 里，一眼能看出「装的是哪版、库在哪、库坏没坏」）：

```
data_source        data_candidates      data_version       data_integrity
data_db_present    db_kind              db_key             build
```

---

## 7. 产物清单（V11.96，`build\windows\_out\`）

| 文件 | 大小 | sha256 前 8 位 | 用途 |
|---|---|---|---|
| `msix\EtymologyRAG_11.132.0.0_x64-withdata.msix` | 891.5 MiB（934,774,998 B） | `e17fb51a` | **推荐**：词库在包内，开箱即用 |
| `msix\EtymologyRAG_11.132.0.0_x64.msix` | 18.6 MiB（19,473,135 B） | `6afd64d2` | 只装程序，词库另装（体积敏感时用） |
| `installer\EtymologyRAG-Setup-11.132.0.0.exe` | 16.6 MiB（17,369,176 B） | `c34da20c` | 路线 B 的程序包 |
| `installer\EtymologyRAG-Data-2026.11.exe` | 832.9 MiB | — | 路线 B 的词库包（9 个库 → `%LOCALAPPDATA%\EtymologyRAG\data`） |

词库本体：**9 个库 / 4.570 GiB**，主库 `unified_db\vocabulary.db` 4.234 GiB（238 万词条）。
这些都是**自签**产物，没有正式代码签名。

---

## 8. 已实测 / 未验证（诚实清单）

**本机实测过的**：打 891.6 MiB 的包（5.25:1，`makeappx` 167 s，单文件 4.234 GiB 被直接收下）、
签名、回读校验 129 个文件、`--selftest` 在「词库放在 `<exe>\data`」时给出 `data_source=found`、
`check_msix` 114 项全绿。

**还没验证的**（写完教程时仍没有管理员权限、开发人员模式也关着）：

1. **MSIX 真装一次**。§1.2–§1.7 的命令与期望输出来自代码与 `docs/MSIX_PACKAGING.md`，
   不是这台机器上跑出来的截图。装完请把 `--selftest` 那 8 行贴回来对一遍。
2. **MSIX 下用户可写数据的落点**。打包应用对 `%LOCALAPPDATA%` 的写入默认会被系统重定向到
   `%LOCALAPPDATA%\Packages\EtymologyRAG.Desktop_<hash>\LocalCache\Local\EtymologyRAG\`，
   卸载时随包清掉。这是 MSIX 的标准行为，但**本项目没实测过**——如果你装完发现单词本
   落在别处，那是这条在起作用，不是 bug。
3. **正式证书（`--pfx`）签名**。证书还没进证书库，这条路径一次都没跑过。
4. 商店上架（身份注册、WACK、截图、年龄分级、隐私政策 URL、`runFullTrust` 说明）全部未做。
