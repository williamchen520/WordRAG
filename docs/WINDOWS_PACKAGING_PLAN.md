# Windows 打包与适配方案（V11.80 候选 · 仅方案，未改一行代码）

> 分支：`feature/windows-package`，从 `1c04f8c`（V11.79）切出
> 日期：2026-10-20
> 状态：**方案待确认**。本文件是设计稿，不是实现记录；确认后才动代码。

---

## 0. 本分支纪律

| 规则 | 落地方式 |
|---|---|
| 只干 Windows 打包 | 新增文件一律在 `build/windows/`、`tests/`、`docs/`；`web_service/` 只加一个**新增**的入口文件，不改进既有逻辑 |
| 发现业务 Bug → 回主干修 | 已知 1 条（见 §8.3 CDN 白屏）：**不在本分支修**，先在 `feature/morphology-databases` 修完再 merge 过来 |
| 不建 Android 分支 | 等 Windows 安装包跑通、打出版本后再切 |

⚠️ 说明一件事：仓库里的 `main` 分支只有 `LICENSE`（从 V10 起就冻结）。**实际主干是
`feature/morphology-databases`**，本分支就是从它切出来的。

---

## 1. 环境确认（均已实测，不是假设）

| 项 | 实测结果 | 结论 |
|---|---|---|
| 解释器 | `F:\etymology-rag\venv_rag\Scripts\python.exe`，**Python 3.12.10**，`AMD64` / 64 位 | ✅ 在虚拟环境里 |
| venv 路径 | 在仓库内 `venv_rag/`，已在 `.gitignore` | ✅ 不会误提交 |
| **PyInstaller** | `pip show pyinstaller` → 空 | ❌ **未安装**，需 `pip install pyinstaller` 进 `venv_rag` |
| **Inno Setup 6** | `C:\Program Files (x86)\Inno Setup 6\ISCC.exe` 不存在 | ❌ **未安装**，需下载安装（约 5 MB） |
| VC++ 运行库 | `vcruntime140.dll` / `msvcp140.dll` 均在 `System32` | ✅ 本机有；但**目标机**另说，见 §6.3 |
| Flask | 3.1.3 + flask-cors 6.0.5 | ✅ |

### 1.1 一个会直接影响产物体积的发现

`venv_rag` 里装着 **9 个后端根本不 import** 的重包：`nltk`、`wiktextract`、
`wikitextprocessor`、`lupa`、`joblib`、`cloudpickle`、`RapidFuzz`、
`python-Levenshtein`、`regex`（这几个是 `data_processing/` 建库用的）。

后端 `web_service/**` 实际只 import 四类：**标准库 + `flask` + `flask_cors` + `requests`**。
（`networkx` 算半个，见 §3.4。）

所以 **`.spec` 里必须写 `excludes`**，否则 PyInstaller 会把 `wiktextract` 拖进来，
产物凭空胖几十 MB 且要处理一堆 lua 动态库。

---

## 2. 载荷盘点（决定安装包能不能做出来的数字）

运行时**真正需要**的文件：

| 内容 | 体积 | 要不要打进包 |
|---|---|---|
| `data/unified_db/vocabulary.db` | **4,533,858,304 B ≈ 4.22 GiB** | 要 |
| `data/*.db` 八个小库（ecdict 74.9M / collocations 145.5M / word_family 81.2M / oewn 41.8M / wordfreq 9.6M / cmudict 5.2M / polarity 1.8M / degree_scale 84K） | **360,042,496 B ≈ 344 MiB** | 要 |
| `frontend/vue_latest/`（html + 24 js + css + img） | 912 KB | 要 |
| `rules/*.json` | 20 KB | 要 |
| `web_service/glossary.json` | ~40 KB | 要（`glossary.py:48` 用 `paths.resource_path('web_service','glossary.json')`，frozen 后就是 `_internal/web_service/`） |
| **合计** | **≈ 4.9 GB（4.66 GiB）** | ⚠️ 单位：本文件表格里的小写 MB/GB 是**十进制**（跟 Windows 文件夹显示一致），
§2.3 的 MiB 是二进制；主库同一个文件 = 4,533,858,304 B = 4,324 MiB = 4.53 GB |

**明确排除**（很容易手滑打进去）：

| 路径 | 体积 | 为什么排除 |
|---|---|---|
| `data/sources/` | 5.6 GB | 建库原料。**不是"零引用"**，而是"只在构建期被打开"——证据见 §2.1、§2.2 |
| `data/unified_index_v2/` | 5.2 GB | 建库中间产物，运行期**确实零引用**（唯一命中是 `ai_helper.py:1508` 的一行注释） |
| `data/unified_db/*.bak*`（4 个） | **13.1 GB** | 手工备份，不是数据 |
| `data/*.bak-*`（3 个） | 226 MB | 同上 |
| **`data/vocab_user.db`**（45 KB） | — | ⚠️ **这是开发者自己的单词本**，打进去等于给每个用户预置了别人的词表 |
| **`data/translation_tm.db`**（8 KB + `-wal`） | — | ⚠️ 开发者的翻译记忆，**并且是 WAL 模式**（见 §4.4） |
| `logs/`、`outputs/`、`tests/`、`data_processing/`、`venv_rag/` | — | 不该上生产线 |

> 📌 排除清单不能靠"记得"，必须写进 `.spec` 的显式 `datas` 列表（白名单制），
> 并在 `tests/check_packaging.py` 里断言「黑名单里的名字一个都不在 `datas` 里」。

### 2.1 运行时数据依赖的**权威清单**（grep 出来的，不是猜的）

`web_service/**` 里全部 `paths.data_path(...)` / `paths.resource_path(...)` 调用，共 17 处：

| 调用 | 次数 | 在包里？ |
|---|---|---|
| `data_path('unified_db','vocabulary.db')` | 1 | ✅ 4,324 MB |
| `data_path('ecdict.db' / 'collocations.db' / 'word_family.db' / 'oewn.db' / 'wordfreq.db' / 'cmudict.db' / 'polarity.db' / 'degree_scale.db')` | 各 1～2 | ✅ 合计 344 MiB |
| `resource_path('frontend','vue_latest')` | 1 | ✅ 912 KB |
| `resource_path('rules','morpheme_variant_rules.json')` | 1 | ✅（连带 `rules/` 整个目录 20 KB） |
| `resource_path('web_service','glossary.json')` | 1 | ✅ 40 KB |
| `resource_path('web_service','morpheme_variant_rules.json')` | 1 | ❌ **死路径**——该文件不存在，V11.77 已查明 5 条候选里有 3 条永远命中不了 |
| `data_path('sources','brown.zip')` | 2 | ❌ 构建期（见 §2.2） |
| `data_path('sources','OANC-1.0.1-UTF8.zip')` | 1 | ❌ 构建期 |
| `data_path('vocab_user.db')` / `data_path('translation_tm.db')` | 各 1 | ❌ **这两个是 `user_db(legacy=...)` 的老位置参数**，只用于"搬一次"，绝不能出现在安装目录里 |

### 2.2 排除原始语料之后，会不会瘸？——三条实测

用户决定：**原始英文数据不打包，只打处理后的库。** 这个决定是对的，但要验，不能想当然：

1. **zip 只在构建期被打开。** `brown_corpus.default_zip()` / `default_oanc_zip()`
   的**全部**调用点落在 `word_family.py --build`（`build_index()` → `build_freq_table()`）
   与 `data_processing/build_collocations.py`。
   而 `web_api.py` **一次都没调过 `build_index`**（grep 零命中）⇒ 请求路径永远碰不到 zip。

2. **派生库是自足的。** 实测 `word_family.is_ready() = True`，
   `family_stems` **893,365 行**、`word_freq` 表存在 → 词族反查与词频排序都不需要 zip。
   同理 `collocations.db`（145 MB）已经是 Brown + OANC 的**成品**，
   `wordfreq.db`（9.6 MB）已经是 `build_freq_table` 的**成品**。

3. **缺语料是降级，不是崩溃。** `build_freq_table` 的注释与实现都是"语料缺失只会降级"
   （退化为按义项数排序）。
   ⚠️ 但启动日志里那句 **"未建索引，需跑 `word_family.py --build`"** 在打包版里
   是**用户做不到的指令**（既没有 `data_processing/`，也没有 `brown.zip`）。
   → 出包时必须让 `word_family.db` 处于"已就绪"状态发出去（当前实测就是 `True`），
   否则日志会教用户去做一件不可能的事。

4. **代价（要说清）**：装机后**无法重建**任何派生库。数据若要更新，
   只能发一个新的词库包（这也是 §10-④ 建议"程序包 + 词库包"分开的理由之一）。

### 2.3 主库 4,324 MiB 的构成（想再瘦的话，看这里）

```
page_size 4096 / page_count 1,106,899 / freelist 0  →  VACUUM 一点也省不下来（本来就没空页）
```

按 rowid 均匀抽样 1,500 行外推（不含索引页）：

| 表 | 行数 | 均行字节 | 外推 |
|---|---|---|---|
| `words` | 2,380,743 | 597 | **1,356 MB** |
| `relations` | 4,940,254 | 129 | 606 MB |
| `relation_categories` | 5,156,540 | 110 | 542 MB |
| `word_sense_tags` | 1,068,425 | 23 | 24 MB |
| **表数据合计** | | | **2,527 MB** |
| **索引 + 开销** | | | **1,796 MB（42%）** |

> ⚠️ 这个数**第一次是错的**：按 `LIMIT 800` 取前 800 行，算出 `words` 均行 4,115 字节、
> 合计 9.3 GB ——比文件本身（4.2 GB）还大。原因是 rowid 靠前的行恰好是长词条。
> 换成 rowid 均匀抽样才对上（2,527 + 1,796 = 4,323 ≈ 4,324 MB）。**抽样口径不同，结论翻面。**

**结论**：42% 的体积是索引。要再瘦只能删"运行时用不到的索引"，那是**数据层**改动
（`data_processing/` 脚本 + 重建库，`API_VERSION` 之外的事），**不属打包分支**。
打包阶段先接受 4.3 GB。

---

## 3. PyInstaller 打包策略

### 3.1 `--onedir`，不用 `--onefile`

| | onedir | onefile |
|---|---|---|
| 首次启动 | 直接读 `_internal/` | **每次启动**先解压 4.9 GB 到 `%TEMP%\_MEIxxxx` |
| 磁盘占用 | 1 份 | 2 份（安装目录 + 临时目录），且临时目录退出才清 |
| 杀软 | 扫一次 | 每次启动都扫一个 5 GB 的自解压 exe |
| 数据更新 | 可只换一个库文件 | 整包重打 |

**4.9 GB 载荷下 onefile 是不可用的**：解压 4.9 GB 至少要几分钟，用户只会看到
"双击了没反应"。**选 onedir**，产物结构：

```
EtymologyRAG\
├─ EtymologyRAG.exe          ← PyInstaller 引导器
└─ _internal\
   ├─ python312.dll, base_library.zip, flask\, requests\ ...
   ├─ data\                  ← --add-data 的目标（4.9 GB 在这）
   ├─ frontend\vue_latest\   ← --add-data
   ├─ rules\                 ← --add-data
   └─ web_service\glossary.json
```

### 3.2 `--windowed` 有一个必须先处理的副作用

`--windowed`（= `--noconsole`）下 **`sys.stdout` / `sys.stderr` 是 `None`**。
本工程有 **72 处裸 `print()`**（`word_family.py` 19 / `ai_helper.py` 18 / `oewn.py` 7 …），
`print()` 打到 `None` 会抛 `AttributeError: 'NoneType' object has no attribute 'write'`。

现有的 `console_io.make_console_safe()` 拦不住：它对 `stream is None` 的处理是
**`continue`（跳过）**——那在"没有输出"时是合理的，但它留下的是 `None`，
于是后面任何一句 `print()` 照炸。而且 `web_api.py` 在 **import 阶段**就调它了。

→ **入口必须在 import `web_api` 之前把 `sys.stdout` / `sys.stderr` 换成非 `None` 的流**
（写 `user_dir/logs/console.log`，`errors='replace'`，带 10 MB 滚动）。
这是 §7 改造清单里第 2 条。**不修这个，双击就是"闪一下没了"，且没有控制台可看。**

### 3.3 `--add-data`：目标路径必须**复刻源码树的相对位置**

`paths.resource_root()` 在 frozen 时返回 `sys._MEIPASS`（onedir 下 = `_internal`）。
所有路径都是 `resource_root()` 往下拼的（`data/…`、`frontend/vue_latest`、`rules/…`、
`web_service/glossary.json`），所以 `--add-data` 的**目标侧不能改名、不能压平**：

```
"../data"                  : "data"
"../frontend/vue_latest"   : "frontend/vue_latest"
"../rules"                 : "rules"
"../web_service/glossary.json" : "web_service"
```

（源码路径相对 `build/windows/`，所以带 `../`。）

> 判据：**打包后 `paths.data_path('unified_db','vocabulary.db')` 必须指到真实文件**。
> 这一条现在是**可自动断言**的（起进程 + 打印 `paths.describe()`），见 §7 的 `check_packaging.py` §2。

### 3.4 用 `.spec` 而不是命令行

原因：`datas` 有 12 条、`excludes` 有十几个、还要写版本信息 / 图标 / `console=False`。
命令行会超长且**不可 review**（改了什么只能靠 diff 一个 2000 字符的字符串）。

`.spec` 关键片段（草案）：

```python
# build/windows/etymology_rag.spec
a = Analysis(
    ['../../web_service/launcher.py'],
    pathex=['../../web_service'],          # ← 关键：web_api.py 用的是 `import ai_helper` 这种
    binaries=[],                           #    「同目录顶层模块」写法，不是包内相对导入
    datas=[('../../data/unified_db/vocabulary.db', 'data/unified_db'),
           ('../../data/ecdict.db', 'data'),
           # … 八个小库 + frontend + rules + glossary.json
           ],
    excludes=['nltk', 'wiktextract', 'wikitextprocessor', 'lupa', 'joblib',
              'cloudpickle', 'RapidFuzz', 'Levenshtein', 'regex', 'tkinter',
              'unittest', 'pydoc', 'pytest'],
    hiddenimports=['flask_cors', 'flask.json'],
    noarchive=False,
)
exe = EXE(..., console=False, icon='app.ico',
          version='version_info.txt')
```

**`pathex` 那行是必须的**：`web_api.py` 里是 `import ai_helper` / `from vocab_sync import bp`
这种**同目录顶层模块**写法（靠"脚本所在目录在 `sys.path[0]`"生效），不是包内相对导入。
不把 `web_service/` 加进 `pathex`，PyInstaller 静态分析就找不到这 20 个模块。

（`networkx` 只在 `web_api.py:1859` 的 `/api/layout` 里 import，而**前端一次都没调过这个接口**。
建议 `pip install networkx` 进 `venv_rag` 保持与开发环境一致——它 2 MB 级；
另一个选择是列进 `excludes`，代价是该接口打包后 500。**这一点请你定**，见 §10-③。）

### 3.5 迭代期不要每次拷 4.5 GB

开发调试阶段反复打全量包会疯（一次 5 分钟起）。`.spec` 读一个环境变量：

```
ERAG_PACK_DB=full   打全量（出安装包时用）
ERAG_PACK_DB=none   不打数据库（日常迭代用，运行时靠 ETYMOLOGY_DATA_DIR 指向开发库）
```

配合**目录联接**（`mklink /J _internal\data ..\data`）就能在"有 4.9 GB 数据"的状态下
测真实路径，而不用真拷贝。这一条能把一次迭代从 5 分钟压到 20 秒。

---

## 4. 路径与数据迁移（这一节我要推翻你的前提，理由在下面）

### 4.1 你的方案 vs 现状

你的设想是：**首次运行把数据库从 `sys._MEIPASS` 复制到用户可写的 `%APPDATA%`**。

这件事在 V11.77 **已经做过一轮设计**，`web_service/paths.py` 里已经写好了三根出口：

| 出口 | frozen 时返回 | 用途 |
|---|---|---|
| `resource_root()` | `sys._MEIPASS`（= `_internal/`） | 只读资源（前端 / rules / 词库） |
| `data_root()` | `resource_root()/data` | 只读词库 |
| `user_dir()` | `%LOCALAPPDATA%\EtymologyRAG` | **可写**：配置 / 单词本 / 翻译记忆 / 日志 |
| `log_dir()` | `user_dir()/logs` | 日志 |
| `user_db(name)` | `user_dir()/name` | 两个可写库 |

也就是说：**只读的 4.9 GB 原地读，可写的两个小库 + 日志 + `ai.json` 去用户目录**——
这条分工是 V11.77 定下的，且 `check_paths.py` 用 8 节 40 项钉住了
（§1 全工程只有 `paths.py` 能读 `__file__`；§3 可写根不许在资源根之下）。

### 4.2 为什么**不建议**把只读词库也复制过去

| | 直接读 `_internal\data`（推荐） | 复制到用户目录（你的原方案） |
|---|---|---|
| 首次启动 | 0 秒 | **4.5 GB 复制**：机械盘 3–8 分钟，SSD 40–90 秒 |
| 磁盘占用 | 4.9 GB | **9.4 GB**（安装目录 4.9 + 用户目录 4.5） |
| 断点 / 中断 | 无风险 | 复制到一半断电 = 半个库，**必须做原子替换 + 哨兵文件** |
| 只读打开 | ✅ 已实测可行（见 §4.3） | ✅ |
| 升级 | 覆盖 `_internal` 即完成 | 要处理"用户目录里是旧库"的合并问题 |
| 用户以为"删了安装目录就干净" | ✅ 是 | ❌ 还留 4.5 GB 在 `LOCALAPPDATA` |

**只读不等于不能读。** 装进 `Program Files` 后普通用户对安装目录**无写权限，
但有读权限**——SQLite 用 `mode=ro`（`db_guard.connect_ro()` 本来就是这么开的）完全不写盘。
我实测了三个库的 `journal_mode`：

```
data/unified_db/vocabulary.db  → ('delete',)
data/ecdict.db                 → ('delete',)
data/collocations.db           → ('delete',)
```

**全是 `delete` 模式，不是 WAL** ⇒ 只读打开不需要 `-wal`/`-shm` 伴生文件，
不会因为"目录不可写"而失败。这是"不复制"能成立的技术前提。

### 4.3 但你担心的那件事是真的，只是它已经发生了

可写的东西**确实**不能留在安装目录：
`vocab_user.db`（单词本）、`translation_tm.db`（翻译记忆）、`logs/`、`ai.json`。
这四样 V11.77 已经全部搬到 `user_dir()`，并且有**老库接管**机制
（`user_db(name, legacy=...)`：目标不存在才复制、0 字节不搬、只复制不删原件）。

打包后 `legacy` 会指向 `_internal/data/vocab_user.db` —— 所以：

> ⚠️ **打包时绝对不能带 `vocab_user.db` / `translation_tm.db`。**
> 否则"接管"会把**开发者的单词本**当成种子发给每一个用户，
> 而这件事在开发机上**完全看不出来**（开发机上两个库本来就是自己的）。

这就是 §2 里把这两个文件列进黑名单的原因。

### 4.4 如果确认要复制（可选项，默认关闭）

我建议保留这个能力但**默认不启用**，供给三类场景：便携 U 盘版 / 网络盘安装 / 用户主动"重建数据"。

设计（若要实现）：

- **触发条件**：`user_dir()/data/.seeded` 不存在 **且** `data_root()` 下主库可读；
- **只对主库做**（4.5 GB），小库直接读 `_internal`（360 MB 复制不值得）；
- **原子化**：先写 `vocabulary.db.part`，`os.replace()` 收尾，再落 `.seeded`；
- **哨兵带指纹**：`.seeded` 内容 = `{size, mtime, pyinstaller_version}`，
  升级后体积变了就提示"数据可更新"，不静默覆盖用户改动；
- **进度可见**：windowed 没有控制台，必须有个窗口（一个 tkinter 进度条即可，
  但要接受多 20 MB 的 Tk 依赖——或者干脆第一版不做这个功能）。

**成本**：首次启动多 3–8 分钟 + 磁盘翻倍 + 一整套失败恢复逻辑。
**收益**：几乎没有（只读库读安装目录就行）。
→ **我的建议是不做**。请你拍板（§10-①）。

### 4.5 `%APPDATA%` 还是 `%LOCALAPPDATA%`

你说的是 `%APPDATA%`（漫游），代码里是 `%LOCALAPPDATA%`，`paths.py` 的 docstring 写明理由：

> Windows 上刻意**不用** `%APPDATA%`（漫游）：4 GB 级词库与日志不该跟着域账户同步。

我同意代码的选择：`%APPDATA%` 在域环境里会被漫游同步到服务器，
一个 4.5 GB 的库每天同步等于把域控打爆。**建议保持 `%LOCALAPPDATA%`**（§10-②）。

---

## 5. 静默启动 + 浏览器弹出 + 端口冲突

### 5.1 入口怎么进（不改业务代码）

`web_api.main()` 里 `--db` 是 `required=True`，桌面上没人会传参数。**新增一个入口**：

```
web_service/launcher.py   （新增，不改 web_api.py 一行）
```

它做四件事，然后调 `web_api.main()`：

```python
# 1) stdout shim —— 必须在 import web_api 之前（web_api 在 import 期就调 make_console_safe）
ensure_streams()

# 2) 选端口（含"单实例检测"）
port, already = pick_port()

# 3) 注入默认参数，走 argparse 的老路，不绕过它
sys.argv = ['EtymologyRAG',
            '--db', paths.data_path('unified_db', 'vocabulary.db'),
            '--port', str(port),
            '--warm-translate', 'off']      # ★ 见 5.5

# 4) 起浏览器轮询线程，然后进 main()（阻塞在 app.run）
threading.Thread(target=open_browser_when_ready, args=(port,), daemon=True).start()
import web_api; web_api.main()
```

**为什么放在 `web_service/` 而不是 `build/windows/`**：
① `web_api.py` 用的是同目录顶层 import，放同目录源码模式下直接能跑，不需要 `sys.path` 手术；
② `check_paths.py` §1 禁止 `paths.py` 之外出现 `__file__` —— 放进 `web_service/` 就自动受这条约束管着，
我不会顺手写出第 20 处 `dirname(dirname(abspath(__file__)))`。

### 5.2 端口：先认领，再退让

```
试 5099 → bind 成功？
   ├─ 是 → 用它
   └─ 否 → GET http://127.0.0.1:5099/api/stats
             ├─ 返回体里有 version + requests 字段 → **是我们自己的实例**：
             │     直接 webbrowser.open 已存在的那个，进程退出（= 单实例）
             └─ 不是 → 试 5100…5199；全占 → 弹原生 MessageBox 说明原因后退出
```

三点细节：

- **不用 `SO_REUSEADDR` 判空闲**：它会让"端口被占"也 bind 成功（Windows 上语义不同），
  判断会反。用"bind 不成功 = 不空闲"的原生行为。
- **不写死 5099**：桌面版首次运行若与开发机冲突，用户只会看到"打不开"。
  区间扫描 100 个端口，写进日志和 `ai.json` 旁边的一个 `last_port`（可选）。
- **单实例靠"端口上是不是我们自己"来判**，不额外引入锁文件/命名互斥量 ——
  一个机制解决两件事，且**崩溃后不会留下僵尸锁**。

### 5.3 浏览器：轮询就绪，不要 sleep

```python
def open_browser_when_ready(port, timeout=60):
    for _ in range(timeout * 4):
        try:
            r = requests.get('http://127.0.0.1:%d/api/stats' % port, timeout=1,
                             proxies={'http': None, 'https': None})   # ★ 绕系统代理
            if r.status_code == 200:
                webbrowser.open('http://127.0.0.1:%d/' % port)
                return
        except Exception:
            pass
        time.sleep(0.25)
```

- **必须轮询**：服务冷启动实测 2.1 s，但机械盘 + 首启杀软扫描可能 20 s+，
  写死 `sleep(3)` 会打开一个"连接被拒绝"的白页，比不开更糟。
- **必须 `proxies={'http': None}`**：本机代理会拦 `127.0.0.1`
  （这坑在本仓库已踩过，`ai/providers.py` 里 loopback 也是 `trust_env=False`）。
- 失败超时 → 不静默，弹 MessageBox 指向 `user_dir/logs/`。

### 5.4 关不掉的问题（windowed 的必然代价）

没有控制台就没有"Ctrl+C"。第一版必须回答"用户怎么退出"：

| 方案 | 代价 |
|---|---|
| 任务管理器手动结束 | 零成本，但用户骂人 |
| 页面里加「退出」按钮 → `POST /api/shutdown` | **要加新路由**（业务改动，得回主干做） |
| 托盘图标（`pystray` + `Pillow`） | 多 2 个依赖、多一个线程；**但这是桌面应用的标准答案** |

**建议**：第一版做**托盘**（左键打开浏览器 / 右键退出），并把它放在
`launcher.py` 里（不碰业务代码）。如果嫌依赖重，退到"任务管理器 + README 说明"。
`POST /api/shutdown` 那条路我**不建议**在打包分支做——它是新接口，按纪律该回主干。

### 5.5 默认 `--warm-translate off`

`warm-translate on` 会在服务一起来就**占 4.4 GB 显存**（为了第一条翻译快 0.6 s）。
源码部署时这是开发者的选择；桌面版装到一个只有 8 GB 显存的用户机上，
这等于"打开网页就把游戏显存吃了"。**launcher 传 `off`**，需要的话在 AI 设置里另说
（注意：现在没有这个开关的 UI，所以就是**默认关**）。

---

## 6. 安装包

### 6.1 Inno Setup 6：**按用户安装**，不要 `Program Files`

```
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\EtymologyRAG
```

理由：装 `Program Files` 需要 UAC（每个用户第一次装都要管理员密码），
而 V11.77 已经把"可写的东西"全部移出安装目录了 —— **安装目录可以是只读的**，
那就没必要为它要管理员权限。
（反过来说：如果 §4 决定"复制到用户目录"，安装目录的只读性就更不重要了。）

### 6.2 5 GB 载荷是这一节最大的不确定性

必须先量、再定参数。三个待测数：

1. PyInstaller onedir 产物总大小（预计 4.95 GB）；
2. `Compression=lzma2/max` 下的实际压缩率（SQLite 里大量文本，我**猜** 55–65%，
   即 setup ≈ 2.5–3.0 GB，但**猜不算数**）；
3. **Inno Setup 能否产出单文件超过 4 GB 的 `setup.exe`**。

第 3 条是硬门槛。**如果不行**，两条退路：

- **A. 分卷**：`DiskSpanning=yes` + `DiskSliceSize=2000000000`，产出
  `setup.exe` + `setup-1.bin` + `setup-2.bin`（用户要一次拿全三个文件，体验差）；
- **B. 拆两个安装包**：`EtymologyRAG-Setup.exe`（程序，~50 MB）+
  `EtymologyRAG-Data-Setup.exe`（词库，~4.5 GB）。好处是**程序可以单独发补丁**，
  数据只在词库更新时重下。我更倾向 B，因为你以后一定会改程序、但不会每周重建词库。

**另外**：`SolidCompression=no` 是刻意的 —— solid 模式对一个 4.5 GB 的库
要求把整个流读进内存做字典，编译时可能吃 8–16 GB 内存，且编译时间翻倍。

### 6.3 VC++ 运行库检测：先看我们**有没有自带**

PyInstaller 会把 `vcruntime140.dll` 作为依赖**收进 `_internal/`**（Python 3.12 官方构建
依赖 VC++ 2015-2022 x64 运行库）。所以顺序应该是：

1. 构建后**检查 `_internal\vcruntime140.dll` 是否存在**；
2. 存在 → 安装包**不需要**额外装 VC++ redist（DLL 跟 exe 走，DLL 搜索顺序优先本地目录）；
3. 不存在（或目标机报 `0xc000007b` / 缺 `msvcp140.dll`）→ 才需要在 Inno 里加检测：

```pascal
[Code]
function VCRedistInstalled: Boolean;
begin
  // 查注册表 HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64
  // 的 Installed=1 且 Version >= 14.0，或直接 FileExists('{sys}\msvcp140.dll')
end;
```

不满足就**提示 + 打开微软下载页**（不静默安装 25 MB 的 redist，安装包已经 3 GB 了，
再加一个静默安装器会让"装不上"更难查）。

> 顺带：`ucrtbase.dll` 在 Windows 10/11 是系统自带的，不用管；本方案**最低目标
> Windows 10 1809 x64**，不支持 32 位。

### 6.4 卸载：用户数据留不留

`[UninstallDelete]` 只删安装目录。卸载时**不删** `%LOCALAPPDATA%\EtymologyRAG`
（单词本 / 翻译记忆 / 设置在里面），但要在卸载结束页提示一句路径，
并提供一个可勾选的"同时删除我的数据"（`[Code]` 里 `DelTree`）。

签名：**没有代码签名证书**，所以 SmartScreen 会拦第一次运行（"更多信息 → 仍要运行"）。
这是现实，要在 README 里写清楚，不要指望用户自己猜。

---

## 7. 改造清单（文件级，按依赖顺序）

| # | 文件 | 动作 | 说明 |
|---|---|---|---|
| 1 | `web_service/launcher.py` | **新增**（~180 行） | stdout shim → 选端口/单实例 → 注入 `sys.argv` → 起浏览器线程 → `web_api.main()`；托盘退出（可选） |
| 2 | `web_service/_stream_shim.py` | **新增**（~70 行） | `sys.stdout/stderr` 为 `None` 时换成写 `user_dir/logs/console.log` 的 UTF-8 流（10 MB 滚动）；**必须在 import `web_api` 前生效** |
| 3 | `build/windows/etymology_rag.spec` | **新增** | `datas` 白名单 12 条 / `excludes` / `pathex` / `console=False` / 图标 / 版本信息 |
| 4 | `build/windows/build.ps1` | **新增** | 一条命令出包：查 venv → `ERAG_PACK_DB` → pyinstaller → 体积报告 → iscc → sha256 |
| 5 | `build/windows/etymology_rag.iss` | **新增** | Inno 脚本（per-user、`Compression=lzma2/max`、`SolidCompression=no`、VC++ 检测、卸载选项） |
| 6 | `build/windows/version_info.txt` | **新增** | exe 的版本资源（`APP_VERSION` 从一条命令生成，避免和 `app.js` 不同步） |
| 7 | `build/windows/app.ico` | **新增** | 图标（现成 `frontend/vue_latest/img/ai-icon.png` 转 ico，或多尺寸手做） |
| 8 | `tests/check_packaging.py` | **新增**（~250 行） | 打包守卫，见下 |
| 9 | `.gitignore` | 改 1 行 | 加 `build/dist/`、`build/**/__pycache__/`、`outputs/installer/` |
| 10 | `docs/WINDOWS_BUILD.md` | **新增** | 给"以后的我"的操作手册（怎么出包、怎么验、常见错误码） |

**`tests/check_packaging.py` 计划 6 节：**

| 节 | 断言 |
|---|---|
| §1 | `launcher.py` / `_stream_shim.py` 里 **0 处 `__file__`**、0 处盘符（与 `check_paths` 同一口径） |
| §2 | `.spec` 的 `datas` **全部**是白名单里的路径；黑名单（`vocab_user.db` / `translation_tm.db` / `*.bak` / `sources` / `logs` / `outputs`）**一条都不在** |
| §3 | `datas` 的目标位置与 `paths` 的四根出口**对得上**（源码相对位置 == 包内相对位置） |
| §4 | `excludes` 覆盖 `nltk` / `wiktextract` / `lupa` / `joblib` / `cloudpickle`（否则产物会胖） |
| §5 | `.iss` 含 `PrivilegesRequired=lowest`、不含 `{pf}`、卸载**不**删用户目录 |
| §6 | 反向约束自测：把 `datas` 里塞一条 `vocab_user.db` → 必红（证明 §2 不是恒真） |

**改完必须跑**：`check_paths`（40 项，新入口最容易踩 §1）+ `check_startup_guards` +
`check_ai_modes` 108 + 无头 35 节 —— 一个都不能红。

---

## 8. 风险清单

### 8.1 高

| # | 风险 | 影响 | 缓解 |
|---|---|---|---|
| 1 | **Inno Setup 打不出 >4 GB 的单文件 setup** | 安装包方案要改成分卷或拆包 | §6.2，**先量再定**；倾向"程序包 + 词库包"两包 |
| 2 | **windowed 下 `sys.stdout = None`** → 72 处 `print()` 全炸 | **双击闪退**，无任何提示 | §7-2 的 shim，且必须在 import `web_api` 之前；验收时专门测"双击后 3 秒内有窗口" |
| 3 | 把 `vocab_user.db` / `translation_tm.db` 打进包 | 每个用户继承开发者的单词本与翻译记忆（**隐私事故**） | §2 黑名单 + `check_packaging.py` §2/§6 双向断言 |
| 4 | 首次启动被 SmartScreen / 杀软拦住 | 用户以为装坏了 | README 写明；图标 + 版本资源齐全能降低误报（不消除） |

### 8.2 中

| # | 风险 | 缓解 |
|---|---|---|
| 5 | 4.5 GB 单文件复制/安装耗时长，用户中途取消 | 安装包分卷后每卷有进度；`[Files]` 把词库放在最后 |
| 6 | 冷启动 2.1 s + 杀软首扫可能 20 s+ | 浏览器轮询 60 s 超时 + 日志；不用固定 `sleep` |
| 7 | 用户机器上 5099 被别的程序占 | 5099–5199 区间扫描；全占则 MessageBox 说明 |
| 8 | 托盘依赖（`pystray`/`Pillow`）增加包体与失败面 | 第一版可以先不做托盘；`POST /api/shutdown` **不**在本分支加（业务改动） |
| 9 | Flask 开发服务器（`threaded=True`）作桌面后端 | 仅监听 `127.0.0.1`，风险可接受；**不**在本分支换 waitress（业务改动） |

### 8.3 已知但**不进本分支**的缺陷（按纪律回主干修）

| # | 缺陷 | 为什么要回主干 |
|---|---|---|
| 10 | **前端 Vue / Cytoscape 走 CDN**（`unpkg.com/vue@3` / `cytoscape@3.28.1`）→ **断网整站白屏**，且无头测试查不出来 | 这是**主干的功能缺陷**（离线不可用），不是打包问题。在打包分支改 = 把"桌面版才需要"的补丁留在分支里，主干永远有洞。**做法：回 `feature/morphology-databases` 把两个库 vendor 到 `frontend/vue_latest/vendor/`（顺便把 `vue.global.js` 换成 `vue.global.prod.js`，现在是开发版，多 350 KB 且带警告），提交后 merge 过来。** |
| 11 | `/api/layout` 依赖 `networkx`，而它**没装在 `venv_rag`** | 前端从没调过这个接口。要么装依赖（环境改动），要么列 `excludes`（接口 500）。**建议装**，见 §10-③ |

---

## 9. 验收标准（出包后逐条打勾）

| # | 判据 | 怎么测 |
|---|---|---|
| 1 | **干净机**（无 Python / 无 venv）双击 `EtymologyRAG.exe` 能起 | 虚拟机快照，或临时改名 `venv_rag` |
| 2 | 双击后 **≤ 5 s** 自动弹出浏览器首页，且 `#app` 有内容 | 秒表 + 截图 |
| 3 | 首页 **27 个路由**里核心 12 个返回 200（`/api/search` `/api/word/<w>` `/api/stats` `/api/ai/status` `/api/ai/config` `/api/word/<w>/collocations` `/api/word/<w>/reference` `/api/word/<w>/wordnet` `/api/word/<w>/pron-us` `/api/degree-scale/status` `/api/translate` `/api/ask`） | 打包后跑一次 smoke 脚本 |
| 4 | **安装目录只读**（`icacls` 去掉写权限）仍能正常查询、写单词本、写日志 | 模拟 Program Files |
| 5 | 日志 / 单词本 / `ai.json` 落在 `%LOCALAPPDATA%\EtymologyRAG`，**安装目录里不多一个文件** | 树对比（`check_paths` §7 的打包版） |
| 6 | 端口 5099 被占时自动换到 5100，浏览器跟到 5100 | 先用 `python -m http.server 5099` 占住 |
| 7 | **双击两次**不会起两个进程（第二次直接开浏览器） | 任务管理器数进程 |
| 8 | **断网**（拔网线/禁用网卡）能正常查词（AI 功能按 V11.78 的 `off` 语义报"无 AI"而不是报错） | 需先修 §8.3-10 |
| 9 | 卸载后 `%LOCALAPPDATA%\EtymologyRAG` 仍在（单词本不丢）；勾选"删除数据"才清 | 卸载 → 重装 → 单词本还在 |
| 10 | 安装包版本号 == `APP_VERSION`（exe 属性里的版本资源也一致） | `Get-Item *.exe \| % VersionInfo` |
| 11 | 守卫全绿：`check_packaging` 6 节 + `check_paths` 40 + `check_startup_guards` + `check_ai_modes` 108 + 无头 35 节 | 一条命令 |

---

## 10. 待你裁决的 4 件事（其余我按上面的建议做）

| # | 问题 | 我的建议 | 备选 |
|---|---|---|---|
| ① | **只读词库要不要复制到用户目录**（你原方案的"从 `_MEIPASS` 复制到 APPDATA"） | **不复制**，直接读 `_internal\data`（只读打开，已验证 `journal_mode=delete`）；可写的小库/日志/配置本来就在用户目录 | 复制：首次启动 3–8 分钟 + 磁盘 9.4 GB + 要写原子替换与哨兵 |
| ② | **用户目录用 `%APPDATA%` 还是 `%LOCALAPPDATA%`**（你写 APPDATA，`paths.py` 用 LOCALAPPDATA） | **保持 `%LOCALAPPDATA%`**：`APPDATA` 会被域账户漫游同步 | 改 `APPDATA`：会动 `paths.py` + 要让 `check_paths` §3 跟着改 |
| ③ | **`networkx`**：装进 `venv_rag` 还是列 `excludes` | **装**（2 MB，保持与开发环境一致，`/api/layout` 不会 500） | 排除：接口打包后 500（前端没调过，暂时无害） |
| ④ | **安装包形态**：单包（可能 3 GB，有 4 GB 上限风险）/ 分卷 / 程序包 + 词库包两个 | **两个包**（程序 ~50 MB 可单独发补丁；词库包只在数据更新时重下） | 单包：用户只下一个文件，但一旦超限就要重做 |

另外两件需要你许可的动作（会改环境，不改代码）：

- `pip install pyinstaller`（进 `venv_rag`，**不重建** venv）；
- 安装 Inno Setup 6（要不要我下？还是你自己装）。

---

## 11. 我不要做的事（避免越界）

- ❌ 不在本分支改 `web_api.py` 的任何一行既有逻辑
- ❌ 不在本分支改前端（CDN 本地化属于主干修复）
- ❌ 不在本分支加新路由（如 `/api/shutdown`）
- ❌ 不动 `main` 分支
- ❌ 不重建 `venv_rag`
- ❌ 不建 Android 分支（等 Windows 出包之后）

---

**下一步**：等你对 §10 的 ① ② ③ ④ 拍板 + 许可环境安装动作，我就按 §7 的顺序开工，
先做 1/2/3（能跑起来的骨架），再谈安装包。
