# MSIX 构建指南（Python + PyInstaller + MSIX）

> 版本 **V11.91**（2026-10-21）· Windows 10 19045 实测 · 全部数字都是本机量出来的
>
> 这份文档回答一个问题：**在这台机器上，怎么从源码打出一个能装的 MSIX，并且下次还能打出一样的**。
> 打包的取舍（为什么是 onedir、为什么词库进包）在 `docs/MSIX_PACKAGING.md`；
> 用户怎么装怎么用见 `docs/INSTALL_AND_USAGE.md`；词库怎么来见 `docs/WINDOWS_PACKAGING_PLAN.md`。

---

## 0. TL;DR：四条命令

```bat
:: ① 冻结（剔 PATH 污染 → 旧产物让位 → PyInstaller → 产物体检）
venv\Scripts\python.exe build\windows\build_app.py

:: ② 出包（二选一；词库进包那个才是商店渠道的形态）
venv\Scripts\python.exe build\windows\make_msix.py --dev-cert
venv\Scripts\python.exe build\windows\make_msix.py --dev-cert --with-data

:: ③ 守卫（包结构 + 版本同步 + 假绿检验）
venv\Scripts\python.exe tests\check_msix.py
venv\Scripts\python.exe tests\_falsify_v1191.py

:: ④ 装（管理员；自签证书必须先信任）
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1
```

实测总耗时（本机，机械盘外的 SSD）：冻结 ≈ 60 s，只装程序的包 ≈ 18 s，
**词库进包的包 4 m 59 s**（其中 `makeappx` 167 s）。

---

## 1. 一次性环境

| 项 | 要求 | 本机实测 |
|---|---|---|
| Python | 3.12.x **x64**（32 位打不出 x64 包） | 3.12.10 x64，venv 在 `venv_rag/` |
| pip 包 | `-r requirements.txt` + **`pyinstaller`** | 同进 venv，**不要 `-g`** |
| Windows SDK | `makeappx.exe` / `signtool.exe` | **10.0.26100.9457**，装在 `F:\` 不在默认路径 |
| Inno Setup 6 | 只有出 exe / 词库包才需要 | 5 MB，`ISCC.exe` |
| 打包机 `PATH` | **必须干净**（见 §3） | 本机历史上有 `F:\Windows Performance Toolkit` |

```bat
python -m venv venv_rag
venv_rag\Scripts\python.exe -m pip install -r requirements.txt pyinstaller
```

**SDK 路径不猜**：`make_msix.py` 按 `注册表 KitsRoot10 → 默认目录 → PATH` 找 `makeappx`。
本机 `KitsRoot10 = F:\`，所以别指望 `C:\Program Files (x86)\Windows Kits\10` 那条默认路径。
找不到时的报错会直接说「装 Windows SDK 或加到 PATH」，不会静默跳过。

---

## 2. 四个阶段，每阶段一个唯一出口

| 阶段 | 唯一出口 | 产物 | 实测 |
|---|---|---|---|
| ① 冻结 | `build/windows/build_app.py` | `_out/EtymologyRAG/`（exe + `_internal/`） | **123 个文件 / 35,656,967 B**（V11.111 实测） |
| ② 打 MSIX | `build/windows/make_msix.py` | `_out/msix/*.msix` | 19,456,550 B / **934,758,413 B**（V11.111 实测） |
| ③ 词库包 | `make_data_version.py` + `ISCC` + `etymology_rag_data.iss` | `_out/installer/EtymologyRAG-Data-2026.11.exe` | 832.9 MiB / 575.5 s |
| ④ 验证 | `tests/check_msix.py` + `--selftest` | — | 114 项 / `ok(9/9, 4.57 GB, data=2026.11)` |

**为什么每阶段只留一个出口**：这些步骤里有一半的坑是「同一个动作在第二个地方也做了一遍，
但参数不一样」。比如版本号只从 `app.js` 读（`.spec`、`make_msix.py` 各读一次，都不自己存常量），
身份只从 `identity.json` 读（清单里的 `{{...}}` 全部由 `make_msix.py` 填），
词库清单只从 `data/DATA_VERSION.json` 读（**绝不去 `os.walk('data')`** —— 那棵树 12 GB，
含 `sources/` 5.6 G、`unified_index_v2/` 5.2 G 和一堆 `.bak`）。

### 2.1 冻结

```bat
venv\Scripts\python.exe build\windows\build_app.py
venv\Scripts\python.exe build\windows\build_app.py --check-only        :: 只体检
venv\Scripts\python.exe build\windows\build_app.py --check-only --dist D:\some\dir
```

它做四件事，缺一件就会重演 V11.90 那次事故：

1. **剔 PATH 污染**（见 §3）；
2. **旧产物改名让位** → `_work/old_EtymologyRAG_<ver>_<HHMMSS>`（见 §4.1；只改名，**绝不删**）；
3. 跑 `PyInstaller --noconfirm --clean --distpath build\windows\_out --workpath build\windows\_work etymology_rag.spec`；
4. **产物体检**：mtime 必须是这次打的、`_internal` 里不许有 `ucrtbase.dll` / `api-ms-win-crt-*.dll`、
   `_internal/frontend/vue_latest/index.html` 必须在。任一条不过就**非 0 退出**，不许带着脏产物出包。

体检的假绿检验在 `tests/_falsify_build_app.py`（11 项，夹具造 5 种坏产物 + 2 项 PATH 消毒）：

```bat
venv\Scripts\python.exe tests\_falsify_build_app.py
```

### 2.2 打 MSIX

```bat
:: 本机验证：自签证书（首次自动签发，落在 _work/msix/devcert/）
venv\Scripts\python.exe build\windows\make_msix.py --dev-cert
venv\Scripts\python.exe build\windows\make_msix.py --dev-cert --with-data

:: 正式分发：真证书 + 时间戳
venv\Scripts\python.exe build\windows\make_msix.py --pfx cert.pfx --pfx-password *** ^
    --timestamp http://timestamp.digicert.com --sha1 <证书SHA1>

:: 只想看看包长什么样（产物名带 -unsigned，防止被当成分发件）
venv\Scripts\python.exe build\windows\make_msix.py --no-sign
```

签名方式**三选一且必须显式**（`--dev-cert` / `--pfx` / `--no-sign`），
少给或给两个都直接报错 —— 不允许「忘了签名」这种事故悄悄溜过去。

`--with-data` 的时间分布（实测）：

| 步骤 | 耗时 |
|---|---|
| staging（9 个库硬链接进 `<程序目录>\data`，同卷 `os.link`） | ≈ 10 s |
| `makeappx pack` | **167 s** |
| 回读校验 129 个文件（流式读 + CRC） | ≈ 120 s |
| 签名 + 校验 | ≈ 2 s |

### 2.3 出包之后先跑守卫

```bat
venv\Scripts\python.exe tests\check_msix.py     :: 114 项，覆盖源形状 + 两族产物
venv\Scripts\python.exe tests\_falsify_v1191.py :: 8 个变异必须全被抓住
```

`check_msix` 的 §5 **按文件名判内容**：`-withdata` 必须含 `data/` 且数量/字节数与清单一致，
不带这个词的包必须一个都不含。这一条是「18 MB 的包被当成 900 MB 的包发出去」的唯一防线。

---

## 3. 最大的坑：打包机的 `PATH` 决定产物

**症状**（V11.90 实测）：同一个 commit，`_internal` 比上一版多 40 个文件、包大 711 KB。

**根因**：PyInstaller **顺着 `PATH` 解析 DLL 依赖**。本机 `PATH` 上有
`F:\Windows Performance Toolkit`，那里有一份 `ucrtbase.dll`，于是：

| 文件 | sha256 前 16 位 | 来自 |
|---|---|---|
| 打进包的 `ucrtbase.dll` | `c04daeba7e7c4b71…` | `F:\Windows Performance Toolkit\` |
| 系统 `C:\Windows\System32\ucrtbase.dll` | `3c60056371f82e47…` | System32 |

PyInstaller 认为「不在 System32 = 需要自带」→ 收下它，并连带收下 39 个
`api-ms-win-crt-*.dll` 转发器。

**两层后果**：

1. **不可复现**：换台机器、或者只是把那个工具目录从 `PATH` 里删了，产物就不一样；
2. **有运行时风险**：`_internal` 在冻结程序的 DLL 搜索路径上，这份外来 CRT 会**顶掉系统自带的那个**。
   本机没观察到崩溃，但这是「在一台机器上不炸、在另一台上炸」的经典形状。

**修法**：**打之前剔 `PATH`**，不是在 `.spec` 里加 `excludes`。
后者会把「本该由系统提供的东西」和「被 PATH 污染抓错的东西」混为一谈。
`build_app.py` 的判据是「这个 `PATH` 目录里有 `ucrtbase.dll` 且不是 `%SystemRoot%` 下的」，比写死一个目录名更耐久。

**为什么守卫抓不到**：`check_runtime_deps` 在**两次**产物上都是 16/0 —— 没有「缺」依赖，
只是多了东西。唯一的判据是**体积对比 + 逐字节比对来源**，这就是 `build_app.py` 体检第 2 条存在的原因。

---

## 4. 其余八个坑

### 4.1 `COLLECT` 会被删目录守卫拦下，日志却说成功

**症状**：日志最后一行 `Build complete!`，`_out` 里却是上一次的产物（mtime 没变）。

**根因**：PyInstaller 重建前会删 `_out/EtymologyRAG` 里 130 个文件，被编辑器的
bulk-delete 守卫拦（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`，>50 个文件）。
它降级处理、不报错，于是「新产物写不进去、旧产物留着」。

**修法**：`build_app.py` 打之前把旧目录改名到 `_work/old_EtymologyRAG_*`（改名是可逆的，删不是），
打完再断言「exe 的 mtime 晚于本次开始时间」。**永远先看 mtime，别只看日志。**

### 4.2 「4 GiB 单文件墙」不存在

打包前担心 `vocabulary.db`（4.234 GiB）超过某个单文件上限。实测：
`makeappx 10.0.26100` **直接收下**，5.25:1 / 167 s，成品 891.6 MiB / 129 个文件。
商店的上限是 **25 GB/包**，不是单文件。所以「必须先拆包」这个假设是错的，别为它改架构。

### 4.3 词库落点必须是 `<程序目录>\data`，不是 `_internal\data`

`launcher.data_candidates()` 的第 0 条是 `app_dir()/data`。`app_dir()` 在冻结后是**exe 所在目录**，
而 `resource_root()` 是 `_internal`。把库放到 `_internal\data`：
包能打、能签、能装，启动后却报「词库未安装」—— 因为候选表里没有那条路径。
这一条同时意味着**不必改 launcher**：词库进包是零代码代价。

### 4.4 staging 里的词库是硬链接，绝不能往里写

`_place()` 同卷用 `os.link`、跨卷才 `copy2`。好处是 staging 只花 10 秒、不额外占 4.5 GB；
代价是 **staging/`data/` 里那份和仓库 `data/` 是同一份 inode**。
往里写 = 改到生产词库。删 staging 目录只删链接，仓库 `data/` 不受影响（实测删完主库仍是
4,546,531,328 B / `words` 2,380,743 行）。

### 4.5 回读校验必须流式

`zipfile.ZipFile.read()` 会把 4.534 GiB 一次性读进内存。`verify_package` 用 `zf.open()` 逐块读：
内存恒定，并顺带让 `zipfile` 校验 CRC —— 原来那条全量 `testzip()`（等于再解一次）可以省掉。

### 4.6 词库包的压缩档必须是 `zip/9`

`lzma2/max` 实测 **2.88 MB/分钟** → 全量 11 小时。`zip/9` 是 575.5 s / 5.88:1。
这条写在 `etymology_rag_data.iss` 的注释里（带实测表），别"优化"它。

### 4.7 同名不同内容的包 = 迟早发错

`-withdata`（891.6 MiB）与不带（18.7 MiB）**体积差 48 倍**，只差一个开关。
所以产物名必须带内容标签：`-withdata`、`-unsigned`。
`check_msix` §5 按文件名分流断言，`install_dev.ps1` 默认跳过 `-unsigned`。

### 4.8 `precheck` 的判据第一版是恒真的

第一版按 `rel.startswith('data/')` 判「词库在不在包里」，而 staging 里的相对路径是
`EtymologyRAG/data/...` → **一个都认不出**，闸门绿着、什么也没证明。
现在按「去掉 `<app_prefix>/` 之后是否以 `data/` 开头」判，并用假目录夹具
（`check_msix` §4.25–§4.33 共九条行为断言）证明它真会红。

---

## 5. 一次完整重打包的 checklist

1. `git status` 干净；改过 `web_service/` 的话版本号六处已同步（跑 `check_version_sync.py`）。
2. 词库没动就跳过 3；**动了就必须**重新生成清单，否则 `--selftest` 会报 `FAIL(size)`。
3. `venv\Scripts\python.exe build\windows\make_data_version.py`（104 s，9 个库 sha256）。
4. `venv\Scripts\python.exe build\windows\build_app.py` → 看体检结论必须 PASS。
5. `venv\Scripts\python.exe build\windows\make_msix.py --dev-cert --with-data`。
6. `venv\Scripts\python.exe tests\check_msix.py` → 114/0。
7. `venv\Scripts\python.exe tests\_falsify_v1191.py` → 8/8。
8. 装一次、跑 `--selftest`、再卸一次（只有这一步能验「真的装得上」）。
9. `git add -A && git commit && git push`（**产物不进仓库**，`_out/` 已被忽略）。
10. 记录本次的三个数：包大小、文件数、耗时 —— 下一版用它们判断「是不是又被打包环境影响了」。

---

## 6. 换证书 / 上商店要改哪里

| 要改的东西 | 改哪 | 别处不要动 |
|---|---|---|
| 包身份（Name / Publisher / 显示名） | `build/windows/msix/identity.json` | `AppxManifest.xml.in` 里全是 `{{...}}`，由脚本填 |
| 签名证书 | `--pfx` + `--pfx-password` + `--timestamp`（+ 可选 `--sha1` 核对） | — |
| Publisher 与证书 Subject | 必须**逐字符**相同，否则 `signtool` 失败（`0x8007000B` / 事件 150） | — |
| 版本 | `frontend/vue_latest/js/app.js` 的 `APP_VERSION` | `.spec` / `make_msix` 都读它；MSIX 的 `Version` 第四段必须是 0（`11.91.0.0`） |
| 图标 | `build/windows/msix/gen_assets.py` 从 `app.ico` 生成，`make_msix` 会先核对一致性 | 手改 PNG 会被判红 |

商店渠道的规则（不用买证书、微软重签、身份必须与 Partner Center 一致、个人注册免费）见
`docs/MSIX_PACKAGING.md` §9，这里只留一句：**商店只收 MSIX，词库包 exe 那条路在商店渠道走不通** ——
这才是「词库进包」的真正理由，不是体积够。

---

## 7. MSIX 下会发生什么：`%LOCALAPPDATA%` 与浏览器

这一节回答两个具体担心：**数据目录会不会被虚拟化重定向搞坏**、**自动拉起浏览器在沙盒里还能不能用**。
结论先给：**功能不受影响**（已用等价夹具实测 10/10），但有两条**跨渠道的副作用**要接受，且
「MSIX 真装」这件事本机仍然没做过。

### 7.1 我们没有用 `%APPDATA%`

全工程唯一的平台判断在 `paths._platform_user_dir()`：Windows 用 **`%LOCALAPPDATA%\EtymologyRAG`**
（不是漫游的 `%APPDATA%`），单词本 / 翻译记忆 / `ai.json` / `consent.json` / 日志全在这一个父目录下。
理由写在 `paths.py` 里：4 GB 级的东西不该漫游；备份只有「备份哪一个目录」一个答案。

### 7.2 写入虚拟化：会被重定向，但功能不受影响

打包应用对 `%LOCALAPPDATA%` 的**写入**默认被系统重定向到
`%LOCALAPPDATA%\Packages\<包族名>\LocalCache\Local\…`（读是直接落到真实路径或虚拟位置，两者合并可见）。
我们没在清单里声明 `desktop6:FileSystemWriteVirtualization` 关闭，所以默认行为生效。

于是：

| 事实 | 后果 |
|---|---|
| 进程自己读自己写，走的都是同一套重定向视图 | **程序照常工作**，单词本、AI 配置不丢 |
| 虚拟位置随包卸载一起删 | 卸载干净（比旧装法剩下 4.57 GiB 好） |
| 包升级（同一包族）保留 | 升级不丢单词本 |
| **与 exe/Inno 渠道不是同一个目录** | MSIX 版和 exe 版**不共享**单词本与 AI 配置。用户换了安装方式会觉得"单词本没了" |

实测（等价夹具，`tests/measure_sandbox_paths.py`，把 `ETYMOLOGY_USER_DIR` 指成
`…\Packages\EtymologyRAG.Desktop_abc123\LocalCache\Local\EtymologyRAG`）：

```
PASS §1 重定向用户目录后服务正常起来  —— 1.8 秒
PASS §2 /api/word/biology 返回 200    —— 78037 字节
PASS §4 /api/data-status               —— ok(9/9, 4.57 GB, data=2026.11)
PASS §5 用户目录里确实产生了文件        —— logs\app_*.log / translation_tm.db / vocab_user.db
PASS §8 查询会话没往 data/ 写任何东西   —— 9/9 未变
PASS §10 只监听 127.0.0.1
```

注意这是**等价夹具**，不是真装：它证明「程序不依赖用户目录的真实位置」，
不能替代「Windows 真的重定向了」这一步。

### 7.3 词库目录真的只读也没问题

`-withdata` 包里 `data/` 在 `WindowsApps` 下（只读）。上面 §8 那条实测说明：
**一次完整查询会话对 9 个库的 mtime/大小没有任何影响**。主库本身也是 `mode=ro` 打开的
（`opendb.py`），`journal_mode=delete` 而不是 WAL —— 所以不会去创建 `-wal`/`-shm`。
这两条合起来才是「只读目录能跑」的充分条件，缺一条都会在真装上炸。

### 7.4 自动拉起浏览器：代码上不会被 MSIX 拦，但这条**没实测**

`launcher.open_browser_when_ready()` 先轮询 `http://127.0.0.1:<port>/` 到 200，再
`webbrowser.open(url)`（Windows 下等于 `os.startfile` → `ShellExecute`）。
打包的 full-trust 应用调用 `ShellExecute` 打开 URL 是允许的（受限的是启动容器内的可执行文件、
以及 AppContainer 的 loopback —— 我们不是 AppContainer）。

**但发现一处瑕疵（未改，记录在此）**：`webbrowser.open` 抛异常时，异常被同一层 `except` 吞掉，
循环继续重试，25 秒后走 `_alert('启动超时')` —— 而服务其实**早就起来了**。
也就是说：万一某个机器上 `ShellExecute` 被策略挡住，用户会看到「启动超时」而不是
「服务已就绪，请手动打开 http://127.0.0.1:5099/」。修法很小（把「就绪判定」与「尝试开浏览器」
拆成两步，开浏览器失败只记一句日志），但要动 `web_service/`，需要一次版本号同步 —— 留到下一版。

### 7.5 端口与防火墙

`web_api.py` 默认 `--host 127.0.0.1`（V11.76 起，旧默认是 `0.0.0.0`）。只绑回环 →
**不会弹 Windows 防火墙对话框**，局域网也访问不到。实测 `netstat` 确认：
`TCP 127.0.0.1:5133 ... LISTENING`。

### 7.6 装完之后的 2 分钟自查

```powershell
# ① 装到哪了
Get-AppxPackage EtymologyRAG.Desktop | Select-Object Name,Version,InstallLocation

# ② 自检（GUI 版，输出进日志）
EtymologyRAG.exe --selftest
Get-Content "$env:LOCALAPPDATA\EtymologyRAG\logs\console.log" -Tail 40
#    期望：data_source=found / data_integrity ok(9/9, 4.57 GB, data=2026.11) / DATA_DIR_OK OK

# ③ 数据到底落在真实路径还是虚拟路径（这一条只有真装才能回答）
Get-ChildItem "$env:LOCALAPPDATA\EtymologyRAG" -ErrorAction SilentlyContinue
Get-ChildItem "$env:LOCALAPPDATA\Packages\EtymologyRAG.Desktop_*\LocalCache\Local\EtymologyRAG" -ErrorAction SilentlyContinue

# ④ 卸载后 4.57 GB 是否跟着走
Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage
```

③ 的两种结果都正常：真实目录里有文件 = 该位置没被虚拟化；虚拟目录里有 = 被重定向了。
无论哪种，只要程序能查词、单词本能保存，就不影响使用。

---

## 8. 未验证清单（诚实）

1. **MSIX 真装**。本机没有管理员、开发人员模式也是关的。§7.6 的命令与期望输出来自代码与等价夹具。
2. **MSIX 下用户可写数据的确切落点**（§7.2 最后一行）。
3. **`--pfx` 真证书签名**：¥600 证书还没进证书库，这条路一次都没跑过。
4. **商店上架**：身份注册、WACK、截图、年龄分级、隐私政策 URL、`runFullTrust` 说明全未做。
5. **每次词库变化都要重发 ~900 MB 整包**：这是「词库进包」的已知代价，不是缺陷。

---

## 9. 相关文件

| 文件 | 作用 |
|---|---|
| `build/windows/build_app.py` | 冻结（PATH 消毒 + 让位 + 体检）**唯一出口** |
| `build/windows/etymology_rag.spec` | PyInstaller 描述（三条硬约束写在文件头） |
| `build/windows/make_msix.py` | staging / `makeappx` / 签名 / 回读校验**唯一出口** |
| `build/windows/msix/AppxManifest.xml.in` | 清单模板（`{{...}}` 由 `make_msix` 填） |
| `build/windows/msix/identity.json` | 包身份**唯一来源** |
| `build/windows/msix/gen_assets.py` | 从 `app.ico` 生成三种图标资产 |
| `build/windows/msix/install_dev.ps1` | 自签场景一键装（信任公钥 + `Add-AppxPackage`） |
| `build/windows/make_data_version.py` | `data/DATA_VERSION.json`（9 库字节数 + sha256） |
| `build/windows/etymology_rag.iss` / `etymology_rag_data.iss` | 两个 Inno 安装包 |
| `tests/check_msix.py` | 包结构与两族产物守卫（114 项） |
| `tests/_falsify_v1191.py` | 上面那套守卫的假绿检验（8 变异） |
| `tests/_falsify_build_app.py` | 冻结体检的假绿检验（11 项） |
| `tests/measure_sandbox_paths.py` | 用户目录重定向 + 词库只读量测（10 项） |
| `docs/MSIX_PACKAGING.md` | 取舍与踩坑（含商店发行 §9） |
| `docs/INSTALL_AND_USAGE.md` | 用户视角的安装与使用 |
