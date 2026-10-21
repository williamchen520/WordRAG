# Windows 打包与适配方案（V11.80 候选 · 仅方案，未改一行代码）

> 分支：`feature/windows-package`，从 `1c04f8c`（V11.79）切出
> 日期：2026-10-20（第 3 稿）
> 状态：**方案已定稿，等你一句"开工"**。本文件是设计稿，不是实现记录。
>
> 第 3 稿改了什么：① 数据**不进 exe、也不进 `_internal`**，改到 `{app}\data`，
> 靠现成的 `ETYMOLOGY_DATA_DIR` 接线（实测，见 §4.1）；② 安装包从"一个 5 GB"
> 改成"程序包 55 MB + 词库包 4.9 GB"；③ 新增 §0.2「数据永不进仓库」的纪律与实测证据。

---

## 0. 本分支纪律

| 规则 | 落地方式 |
|---|---|
| 只干 Windows 打包 | 新增文件一律在 `build/windows/`、`tests/`、`docs/`；`web_service/` 只加**新增**的入口文件，不改进既有逻辑 |
| 发现业务 Bug → 回主干修 | 已知 1 条（见 §8.3 CDN 白屏）：**不在本分支修**，先在 `feature/morphology-databases` 修完再 merge 过来 |
| 不建 Android 分支 | 等 Windows 安装包跑通、打出版本后再切 |
| **数据永不进仓库** | 代码/脚本/文档进 `feature/windows-package`；`data/`（4.7 GB）只跟着安装包走，**一个字节都不提交**。见 §0.2 |

⚠️ 说明一件事：仓库里的 `main` 分支只有 `LICENSE`（从 V10 起就冻结）。**实际主干是
`feature/morphology-databases`**，本分支就是从它切出来的。

### 0.2 仓库与交付物的三条流向（用户 2026-10-20 定调）

**这条是硬纪律，不是偏好**：本分支存在的理由是"可能要改/加 Windows 特有的代码"，
所以改完的**代码照常提交到这个分支**；但**数据库不进代码仓库** —— 它只跟着安装包走。

```
① 代码  ──► feature/windows-package ──► Gitee（照常 push）
                launcher.py / _stream_shim.py / *.spec / *.iss / build.ps1
                tests/check_packaging.py / docs/*.md / .gitignore
                体积：几 MB

② 数据  ──► 你本机 <仓库根>\data  ──► 打成「词库包」──► 用户
                ✗ 不进 git（一个字节都不进）

③ 产物  ──► build/windows/_out/  ──► 你手动上传网盘 ──► 用户
                ✗ 不进 git
```

**现状实测（不是"应该"）**：

| 检查 | 命令 | 结果 |
|---|---|---|
| `data/` 是否被忽略 | `git check-ignore -v data/word_family.db` | ✅ `.gitignore:33:data/` |
| 仓库里有没有已纳管的 data 文件 | `git ls-files data` | ✅ **空** |
| 全仓有没有二进制数据库/压缩包 | `git ls-files \| grep -iE '\.(db\|sqlite\|zip\|7z\|exe\|bak)$'` | ✅ **空** |
| `venv_rag` / `logs` | `git check-ignore -v logs` | ✅ 已忽略 |

也就是说：**这条纪律现在已经成立**，不需要"以后注意"，需要的是**别在打包时破例**
（比如图省事把 `.spec` 里的 `datas` 指向 `../data` 就跑 `git add -A` —— `data/` 被忽略，
这条其实安全；真正的风险是**把产物目录**建在仓库里却没忽略，见下表）。

产物侧还需补 4 条忽略规则（本版加，见 §7-9）：

```
/build/windows/_work/      # PyInstaller 中间目录
/build/windows/_out/       # dist（exe + 词库包）
*.exe  *.msi  *.7z         # 万一有人手工放到仓库里
```

> 判据：**任何时候 `git status` 里出现 `data/` 或 `_out/` 下的文件，就是纪律被破了** ——
> 不看内容，直接 `git restore --staged`。这条要写进 `check_packaging.py` §7（新增）。

---

## 1. 环境确认（均已实测，不是假设）

| 项 | 实测结果 | 结论 |
|---|---|---|
| 解释器 | `<仓库根>\venv_rag\Scripts\python.exe`，**Python 3.12.10**，`AMD64` / 64 位 | ✅ 在虚拟环境里 |
| venv 路径 | 在仓库内 `venv_rag/`，已在 `.gitignore` | ✅ 不会误提交 |
| **PyInstaller** | `pip show pyinstaller` → 空 | ❌ **未安装**，需 `pip install pyinstaller` 进 `venv_rag` |
| **Inno Setup 6** | `C:\Program Files (x86)\Inno Setup 6\ISCC.exe` 不存在 | ❌ **未安装**，需下载安装（约 5 MB） |
| VC++ 运行库 | `vcruntime140.dll` / `msvcp140.dll` 均在 `System32` | ✅ 本机有；但**目标机**另说，见 §6.3 |
| Flask | 3.1.3 + flask-cors 6.0.5 | ✅ |
| **networkx** | 未安装；`/api/layout` 才用它 | ⏳ **已定：装**（§10-③），装完要进 `build.ps1` 预检 |

> 三件环境动作（`pyinstaller` / `networkx` / Inno Setup 6）都在 `venv_rag` **内部**
> 或系统目录完成，**不重建 venv**、不改 `requirements.txt` 之外的任何东西。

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

运行时**真正需要**的文件 —— 按**装到哪**分成两组，这是本版的核心结构：

| 内容 | 体积 | 装到哪 | 归哪个包 |
|---|---|---|---|
| `data/unified_db/vocabulary.db` | **4,533,858,304 B ≈ 4.22 GiB** | `{app}\data\unified_db\` | **词库包** |
| `data/*.db` 八个小库（ecdict 74.9M / collocations 145.5M / word_family 81.2M / oewn 41.8M / wordfreq 9.6M / cmudict 5.2M / polarity 1.8M / degree_scale 84K） | **360,042,496 B ≈ 344 MiB** | `{app}\data\` | **词库包** |
| `frontend/vue_latest/`（html + 24 js + css + img） | 912 KB | `_internal\frontend\vue_latest\` | 程序包 |
| `rules/*.json` | 20 KB | `_internal\rules\` | 程序包 |
| `web_service/glossary.json` | ~40 KB | `_internal\web_service\`（`glossary.py:48` 用 `paths.resource_path('web_service','glossary.json')`） | 程序包 |
| Python 运行时 + Flask + requests | ≈ 35–45 MB | `_internal\` | 程序包 |
| **程序包小计** | **≈ 50–60 MB** | | |
| **词库包小计** | **≈ 4.89 GB（4.56 GiB）** | | |

> ⚠️ 单位：本文件表格里的小写 MB/GB 是**十进制**（跟 Windows 文件夹显示一致），
> §2.3 的 MiB 是二进制；主库同一个文件 = 4,533,858,304 B = 4,324 MiB = 4.53 GB

**关键区别**：`data/` 走 `--add-data` 进 `_internal\` 是**原方案**；本版改成**根本不进
`_internal`**，而是由词库包直接装到 `{app}\data\`，运行时靠 `ETYMOLOGY_DATA_DIR`
指过去（§4.1 已实测）。差别是**换库不需要重打 exe**。

**明确排除**（很容易手滑打进去）：

| 路径 | 体积 | 为什么排除 |
|---|---|---|
| `data/sources/` | 5.6 GB | 建库原料。**不是"零引用"**，而是"只在构建期被打开"——证据见 §2.1、§2.2 |
| `data/unified_index_v2/` | 5.2 GB | 建库中间产物，运行期**确实零引用**（唯一命中是 `ai_helper.py:1508` 的一行注释） |
| `data/unified_db/*.bak*`（4 个） | **13.1 GB** | 手工备份，不是数据 |
| `data/*.bak-*`（3 个） | 226 MB | 同上 |
| **`data/vocab_user.db`**（45 KB） | — | ⚠️ **这是开发者自己的单词本**，打进去等于给每个用户预置了别人的词表 |
| **`data/translation_tm.db`**（8 KB + `-wal`） | — | ⚠️ 开发者的翻译记忆，而且是 **WAL 模式**（可写库必须离开安装目录，见 §4.4） |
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
   只能发一个新的词库包 —— 这也正是 §6.2 把包拆成"程序包 + 词库包"的理由：
   数据更新不该逼你重传程序，程序更新也不该逼用户重下 4.9 GB。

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
| 首次启动 | 直接读 `_internal/` | **每次启动**先解压到 `%TEMP%\_MEIxxxx` |
| 磁盘占用 | 1 份 | 2 份（安装目录 + 临时目录），且临时目录退出才清 |
| 杀软 | 扫一次 | 每次启动都扫一个自解压 exe |
| 数据更新 | 可只换一个库文件 | 整包重打 |

**选 onedir**，产物结构（本版：`data\` 在 `_internal\` **外面**）：

```
{app}\  =  %LOCALAPPDATA%\Programs\EtymologyRAG\
├─ EtymologyRAG.exe          ← PyInstaller 引导器（约 1 MB）
├─ _internal\                ← 程序包，约 50 MB
│  ├─ python312.dll, base_library.zip, flask\, requests\ ...
│  ├─ frontend\vue_latest\   ← --add-data
│  ├─ rules\                 ← --add-data
│  └─ web_service\glossary.json
└─ data\                     ← ★ 词库包，4.9 GB，**与 exe 平级**
   ├─ unified_db\vocabulary.db
   ├─ ecdict.db / collocations.db / word_family.db / ...
   └─ DATA_VERSION.json      ← 可选，见 §12
```

**为什么 `data\` 必须在外面**（而不是 `_internal\data`）：

| | `_internal\data`（原方案） | `{app}\data`（本版） |
|---|---|---|
| 你发新库 | 重打 exe、让用户重装程序 | **发一个库文件，用户覆盖即可** |
| 程序更新 | 要连着 4.9 GB 一起重下 | 只下 50 MB |
| 用户想换/删库 | 要动 `_internal`（不该动的地方） | 就在程序旁边，看得见 |
| 磁盘 | 1 份 | 1 份（没有重复） |

**代价只有一条**：`_internal` 与 `data` 不再是一个整体，所以必须靠
`ETYMOLOGY_DATA_DIR` 把两者接起来（§4.1），而这个接线口**是现成的**，不改代码。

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
所有 `resource_path()` 都是 `resource_root()` 往下拼的（`frontend/vue_latest`、`rules/…`、
`web_service/glossary.json`），所以 `--add-data` 的**目标侧不能改名、不能压平**。

**本版只剩 3 条**（`data/` 不进 `_internal` 了）：

```
"../frontend/vue_latest"       : "frontend/vue_latest"
"../rules"                     : "rules"
"../web_service/glossary.json" : "web_service"
```

（源码路径相对 `build/windows/`，所以带 `../`。）

而**词库不归 `.spec` 管**，归词库包的 `[Files]` 管：

```ini
; etymology_rag_data.iss
[Files]
Source: "{#SrcData}\unified_db\vocabulary.db"; DestDir: "{app}\data\unified_db"; Flags: ignoreversion
Source: "{#SrcData}\*.db"; DestDir: "{app}\data"; Flags: ignoreversion
```

> 判据有两条，都要能自动断言（见 §7 的 `check_packaging.py`）：
> ① 打包后 `paths.data_path('unified_db','vocabulary.db')` 必须指到**真实存在的文件**；
> ② 该路径必须在 `_internal` **之外**（证明外挂真的生效，没退回默认）。
> 这两条现在是可测的（起进程 + 打印 `paths.describe()`）。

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
    datas=[('../../frontend/vue_latest', 'frontend/vue_latest'),
           ('../../rules', 'rules'),
           ('../../web_service/glossary.json', 'web_service'),
           ],                              # ★ 只有 3 条 —— 词库不在这里（见 §3.3）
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
**已定：装**（§10-③）。它 2 MB 级，装了之后 `/api/layout` 不会 500；
代价是 `pip install networkx` 这一步要进 `build.ps1` 的预检（缺了就报错，不要静默 500）。

### 3.5 迭代期不要每次拷 4.5 GB

`.spec` 里**已经没有数据了**，所以正式打包本身就是 20 秒级 —— 这是"数据外挂"白拿的好处。
开发调试时只要程序包 + 一个指向开发库的环境变量：

```
set ETYMOLOGY_DATA_DIR=<仓库根>\data
```

就能在"程序是打包版、数据是仓库里那份"的混合状态下测真实路径，**一个字节都不用拷**。

需要测"装机形态"（`{app}\data`）时，用一个**目录联接**把 `_out\EtymologyRAG\data`
指到开发库（`mklink /J`，不需要管理员权限）：

```
mklink /J build\windows\_out\EtymologyRAG\data <仓库根>\data
```

> 注意：junction 只用于本机验证，**绝不能进安装包**（Inno 会把 4.5 GB 老老实实压进去，
> 或者更糟 —— 看到一个链接报错）。所以 `build.ps1` 在 `iscc` 之前要**断言
> `_out\EtymologyRAG\data` 不存在**，实包走词库包。

---

## 4. 路径与数据迁移（数据在 exe 旁边，靠现成的环境变量接线）

### 4.1 结论：`{app}\data` + `ETYMOLOGY_DATA_DIR`，**不改一行代码**

`paths.py` 从 V11.77 起就有两个环境变量出口，其中一个正好是这件事需要的：

```python
ENV_DATA_DIR = 'ETYMOLOGY_DATA_DIR'

def data_root():
    override = os.environ.get(ENV_DATA_DIR)
    if override:
        return _check_abs(override, ENV_DATA_DIR)   # 相对值直接 ValueError
    return os.path.join(resource_root(), 'data')
```

`launcher.py` 在 **import 任何 web_service 模块之前**把这个变量设成
`<exe 所在目录>\data`，于是 `data_root()` 指向外挂目录，**17 处 `paths.data_path(...)`**
一次性全部跟着走，`paths.py` 一个字都不用改。

**我实测过（伪造 `sys.frozen` / `sys._MEIPASS` / `sys.executable` 三件套跑的真探针）**：

```
=== ① 纯 frozen，不设 ENV_DATA_DIR（= 数据打进 _internal）===
  resource_root : ...\EtymologyRAG\_internal
  data_root     : ...\EtymologyRAG\_internal\data          ← 原方案
  data_path     : ...\EtymologyRAG\_internal\data\unified_db\vocabulary.db

=== ② frozen + ENV_DATA_DIR=<exe>\data（= 本版做法）===
  resource_root : ...\EtymologyRAG\_internal                ← 程序资源仍在这
  data_root     : ...\EtymologyRAG\data                     ← ★ 出来了
  data_path     : ...\EtymologyRAG\data\unified_db\vocabulary.db
  user_db       : ...\user\vocab_user.db                    ← 可写库仍在用户目录

=== ③ 相对值必须被拒绝 ===
  ✓ 已拒绝: ETYMOLOGY_DATA_DIR 必须是绝对路径，收到相对值 'data'
```

再确认一遍**没有别的路能绕开它**（这决定了改动是不是真的为零）：

| 检查 | 结果 |
|---|---|
| `grep 'resource_root()'` 在 `web_service/**`（除 `paths.py`） | **零命中** —— 没人自己拼 `data` |
| `grep "join(.*'data')"` 同上 | **零命中** |
| `resource_path()` 的 4 处调用 | 都是 `frontend` / `rules` / `web_service/glossary.json`，**都不在 data 下** |

所以：**读词库走 `data_root()`（被外挂），读程序资源走 `resource_root()`（留在 `_internal`），
可写四样走 `user_dir()`（去 `%LOCALAPPDATA%`）** —— 三条路互不干扰。

> `--db` 仍然要在 launcher 里注入（`web_api.main()` 的 `--db` 是 `required=True`），
> 但它现在**不再是"主库特例"**：传的值就是 `paths.data_path('unified_db','vocabulary.db')`，
> 和别的库走同一条口径。少一个特例，就少一个只在打包后才炸的洞。

### 4.2 三层出口（V11.77 定的，本版一行没改）

| 出口 | frozen 时返回 | 本版怎么用 |
|---|---|---|
| `resource_root()` | `sys._MEIPASS`（= `_internal/`） | 程序资源：前端 / rules / glossary |
| `data_root()` | **`ETYMOLOGY_DATA_DIR`**（= `{app}\data`） | 全部 10 个词库 |
| `user_dir()` | `%LOCALAPPDATA%\EtymologyRAG` | 配置 / 单词本 / 翻译记忆 / 日志 |
| `log_dir()` | `user_dir()/logs` | 日志 |
| `user_db(name)` | `user_dir()/name` | 两个可写库 |

`check_paths.py` 用 8 节 40 项钉住了两条铁律（§1 全工程只有 `paths.py` 能读 `__file__`；
§3 可写根不许在资源根之下）。**本版不碰这两条** —— 外挂目录是"读"的，可写四样仍在用户目录。

### 4.3 为什么**不**把词库装到 `%APPDATA%` / `%LOCALAPPDATA%`

你最初的设想是"从 `_MEIPASS` 复制到用户可写目录"。现在数据已经不在 `_MEIPASS` 里了，
这个动作就没有理由存在了。但"装在用户目录"仍然是个选项，我反对：

| | `{app}\data`（推荐） | `%LOCALAPPDATA%\EtymologyRAG\data` |
|---|---|---|
| 用户能否看懂 | ✅ 就在程序旁边 | ❌ 藏在 AppData，用户找不到 |
| 卸载是否干净 | ✅ 删安装目录即干净 | ❌ 卸载后偷偷留 4.3 GB |
| 你发新库怎么教用户 | "覆盖程序目录里的 data" | "打开 `%LOCALAPPDATA%\EtymologyRAG`…" |
| 重装程序后 | 数据跟着安装包走（见 §6.4 的"保留"选项） | 数据本来就不动 |
| 只读打开是否可行 | ✅ 见下 | ✅ |

**只读打开是可行性的前提，我实测了三个库的 `journal_mode`**：

```
data/unified_db/vocabulary.db  → ('delete',)
data/ecdict.db                 → ('delete',)
data/collocations.db           → ('delete',)
```

**全是 `delete` 模式，不是 WAL** ⇒ `mode=ro`（`db_guard.connect_ro()` 本来就这么开）
不需要 `-wal`/`-shm` 伴生文件，**目录不可写也能读**。所以数据放哪都行，那就放用户看得见的地方。

### 4.4 可写的东西确实不能留在安装目录 —— 而且它已经搬走了

`vocab_user.db`（单词本）、`translation_tm.db`（翻译记忆）、`logs/`、`ai.json`。
这四样 V11.77 已全部搬到 `user_dir()`，并且有**老库接管**机制
（`user_db(name, legacy=...)`：目标不存在才复制、0 字节不搬、只复制不删原件）。

打包后 `legacy` 会指向 `data_path('vocab_user.db')` = **`{app}\data\vocab_user.db`** —— 所以：

> ⚠️ **词库包里绝对不能带 `vocab_user.db` / `translation_tm.db`。**
> 否则"接管"会把**开发者的单词本**当成种子发给每一个用户，
> 而这件事在开发机上**完全看不出来**（开发机上两个库本来就是自己的）。

这就是 §2 里把这两个文件列进黑名单的原因。数据外挂之后，这个风险**没有变小反而更近**：
`{app}\data` 就是 `<仓库根>/data` 的原样拷贝，一个 `xcopy /E` 就把它们带进去了。

### 4.5 `%APPDATA%` 还是 `%LOCALAPPDATA%`

你说的是 `%APPDATA%`（漫游），代码里是 `%LOCALAPPDATA%`，`paths.py` 的 docstring 写明理由：

> Windows 上刻意**不用** `%APPDATA%`（漫游）：4 GB 级词库与日志不该跟着域账户同步。

我同意代码的选择：`%APPDATA%` 在域环境里会被漫游同步到服务器，
一个 4.5 GB 的库每天同步等于把域控打爆。**保持 `%LOCALAPPDATA%`**（§10-②，已定）。
（只影响可写那几样，1 MB 级；词库不在这里。）

---

## 5. 静默启动 + 浏览器弹出 + 端口冲突

### 5.1 入口怎么进（不改业务代码）

`web_api.main()` 里 `--db` 是 `required=True`，桌面上没人会传参数。**新增一个入口**：

```
web_service/launcher.py   （新增，不改 web_api.py 一行）
```

它做五件事，然后调 `web_api.main()`：

```python
# 1) stdout shim —— 必须在 import web_api 之前（web_api 在 import 期就调 make_console_safe）
ensure_streams()

# 2) ★ 把 data_root() 接到 exe 旁边的 data\（必须在 import 任何 web_service 模块之前）
os.environ['ETYMOLOGY_DATA_DIR'] = os.path.join(app_dir(), 'data')

# 3) 选端口（含"单实例检测"）
port, already = pick_port()

# 4) 注入默认参数，走 argparse 的老路，不绕过它
sys.argv = ['EtymologyRAG',
            '--db', paths.data_path('unified_db', 'vocabulary.db'),   # 现在和别的库同口径
            '--port', str(port),
            '--warm-translate', 'off']      # ★ 见 5.5

# 5) 起浏览器轮询线程，然后进 main()（阻塞在 app.run）
threading.Thread(target=open_browser_when_ready, args=(port,), daemon=True).start()
import web_api; web_api.main()
```

**`app_dir()` 怎么算**（这是 launcher 里唯一需要 `sys.frozen` 分支的地方）：

```python
def app_dir():
    """exe 所在目录；源码运行时是仓库根（方便开发时直接 `python launcher.py`）。"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
```

⚠️ 这段会**踩 `check_paths.py` §1**（全工程只许 `paths.py` 读 `__file__`）。两个选择：

- **A（推荐）**：给 `paths.py` **加一个** `app_dir()` 出口（5 行），launcher 调它。
  这是**加**不是**改**，`check_paths` §1 的 AST 断言指名允许 `paths.py`，不会红；
- B：launcher 自己算 —— 那 `check_paths` §1 会红，得去改守卫的允许名单（等于给洞开口子）。

选 A。`paths.app_dir()` 源码模式返回 `resource_root()`（= 仓库根），frozen 返回 exe 目录，
语义和 `resource_root()` 的区别只在 onedir（一个 `_internal`、一个外面）。

**为什么放在 `web_service/` 而不是 `build/windows/`**：
① `web_api.py` 用的是同目录顶层 import，放同目录源码模式下直接能跑，不需要 `sys.path` 手术；
② `check_paths.py` §1 的约束才管得着它 —— 放进 `web_service/` 就不会有人顺手写出第 20 处
`dirname(dirname(abspath(__file__)))`。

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

⚠️ 注意这条和"数据在 `{app}\data`"是**同一个前提的两面**：正因为可写四样在
`%LOCALAPPDATA%`，安装目录才可以只读；正因为安装目录只读，数据放里面才安全。
**任何一条被破坏，另一条也跟着塌** —— 所以 §9-4 的验收项（去掉写权限仍能写单词本）
是这两条的联合检验。

### 6.2 两个安装包：程序包 50 MB + 词库包 4.9 GB

数据外挂之后，"一个 5 GB 的 setup"这个问题**自动消失了** —— 因为最大的那个文件
（4,324 MiB 的主库）本来就该单独发。

| 包 | 内容 | 装到 | 未压缩 | 预计压缩后 | 什么时候重发 |
|---|---|---|---|---|---|
| `EtymologyRAG-Setup-x.y.z.exe` | exe + `_internal\`（Python/Flask/前端/rules） | `{app}` = `%LOCALAPPDATA%\Programs\EtymologyRAG` | **≈ 34 MB** | **16.6 MB**（11.85 实测） | 每次改代码（本项目的常态） |
| `EtymologyRAG-Data-2026.11.exe` | **9 个词库** + `DATA_VERSION.json` | `%LOCALAPPDATA%\EtymologyRAG\data` | **≈ 4.91 GB（4.57 GiB）** | **833 MiB（0.87 GB）** —— 2026-10-21 实测 | 只在数据变了 |

**词库的落点为什么不是 `{app}\data`（V11.85 改动）**：`{app}` 是程序自己的安装目录，
而 MSIX 版的程序在 `WindowsApps\` 下、那个目录**只读** —— 4.56 GB 根本写不进去。
改成固定的 `%LOCALAPPDATA%\EtymologyRAG\data` 之后：

- 它就是 `launcher.data_candidates()` 的**第 2 条**，Inno 版 / MSIX 版 / 便携版都从这里读；
- 词库包不再需要「先找程序装在哪」，也就不会再把 MSIX 用户挡在门外
  （那一版的做法是查 `Uninstall\{AppId}_is1` 的 `InstallLocation`，MSIX 不写这一项）；
- 程序升级不碰这 4.56 GB；词库包升级也不碰程序；
- 这个目录**已经**是用户可写数据目录（单词本/日志/`ai.json` 都在这），
  所以卸载时只许删 `{app}\data` 这一个子目录，绝不能 `DelTree({app})`。

代价是「便携版把 data 放 exe 旁边」仍然是**第 1 条**候选 —— 手动拷贝的便携用户不受影响。

**为什么不是"一个包打天下"**：你以后一定会频繁改程序、但不会每周重建词库。
单包方案下每次改一行前端都要重传 3 GB —— 这不合理。

**为什么不是"分卷"**（`DiskSpanning`）：用户要一次拿全 `setup.exe` + `setup-1.bin` + …
少一个就装不上，且丢一个就得整包重下。两个**语义清晰**的包比三个编号文件好解释得多。

**「压缩后 2.5–3 GB」这个预估是错的，实测 831 MiB**（2026-10-21 首次真构建）：
SQLite 页里大量重复文本与填充，整体压缩率 **5.62:1**（先用 120 块 × 2 MB 均匀采样预估
6.24，实测偏低 —— 采样偏乐观，这条本身值得记住）。
所以既碰不到 2 GB 的老坎，也碰不到 4 GB 的新坎（Inno Setup **6.5.2 起**单包上限从约
2 GB 提到约 4 GB；更早的版本超过 2 GB 必须 `DiskSpanning=yes`）。
真正的坑不在大小，在**压缩档**：`lzma2/max` 在本机只有 2.88 MB/分钟输出 → 全量
**约 11 小时**（实测跑了一刻钟就砍掉）；换 `zip/9` 后 **683 秒**出包。
详见 `etymology_rag_data.iss` 里那张实测表 —— **能跑完的档位才是对的档位**。

**另外**：`SolidCompression=no` 是刻意的 —— solid 模式对一个 4.5 GB 的库
要求把整个流读进内存做字典，编译时可能吃 8–16 GB 内存，且编译时间翻倍。

### 6.2b 首次安装要装两次 —— 这是唯一的功能性缺点

```
先 EtymologyRAG-Setup.exe   → 程序能启动，但会提示"未找到词库"
再 EtymologyRAG-Data-*.exe  → 装上 4.9 GB，重启即用
```

**程序包必须在启动时明确提示这件事**（而不是弹一堆 Flask 异常）：
`launcher.py` 在起服务前先检查 `data_root()` 下主库是否存在，不存在就
MessageBox 一句「词库未安装：请先运行 EtymologyRAG-Data-*.exe」并退出。
**这条检查很便宜，但不能省** —— 否则用户看到的是"闪一下没了"（windowed 下连报错都看不见）。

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

### 6.4 卸载：三个东西三种命运

现在有三块东西，卸载策略必须分开写，**不能一把删**：

| 东西 | 在哪 | 程序包卸载时 | 词库包卸载时 |
|---|---|---|---|
| 程序（exe + `_internal`） | `{app}` | **删** | 不动（它没装这个） |
| **词库（4.9 GB）** | `{app}\data` | **不删**（不是你装的） | 删（可选，见下） |
| 用户数据（单词本/翻译记忆/设置） | `%LOCALAPPDATA%\EtymologyRAG` | **不删** + 结束页提示路径 + 可勾选"一并删除" | 不动 |

两个容易翻车的点：

1. **程序包卸载不能 `[UninstallDelete] Type: filesandordirs; Name: "{app}"`**
   —— 那会把 `data\` 一起端了，用户"只是想升级程序"就丢了 4.3 GB。
   正确写法是只列 `_internal` 和 exe（Inno 本来就只删它自己记录过的文件，
   **前提是别写通配的 `{app}` 删除项**）。
2. **词库包卸载默认也不删**，但提供一个复选框「同时删除词库（4.9 GB）」——
   因为 4.9 GB 是用户可能想立刻回收的空间，而删除本身**跳回收站太慢**（4 GB 文件进回收站
   也要几十秒），所以直接 `DelTree` 并明确告知"不可恢复"。

签名：**没有代码签名证书**，所以 SmartScreen 会拦第一次运行（"更多信息 → 仍要运行"）。
这是现实，要在 README 里写清楚，不要指望用户自己猜。

签名：**没有代码签名证书**，所以 SmartScreen 会拦第一次运行（"更多信息 → 仍要运行"）。
这是现实，要在 README 里写清楚，不要指望用户自己猜。

---

## 7. 改造清单（文件级，按依赖顺序）

| # | 文件 | 动作 | 说明 |
|---|---|---|---|
| 1 | `web_service/paths.py` | **加 5 行**（`app_dir()`） | 唯一需要碰既有文件的改动：返回 exe 所在目录（frozen）/ 仓库根（源码）。**加**一个出口，不改任何现有逻辑，`check_paths` §1 的 AST 白名单本来就允许它 |
| 2 | `web_service/_stream_shim.py` | **新增**（~70 行） | `sys.stdout/stderr` 为 `None` 时换成写 `user_dir/logs/console.log` 的 UTF-8 流（10 MB 滚动）；**必须在 import `web_api` 前生效** |
| 3 | `web_service/launcher.py` | **新增**（~200 行） | shim → 设 `ETYMOLOGY_DATA_DIR` → 查主库存在（§6.2b）→ 选端口/单实例 → 注入 `sys.argv` → 起浏览器线程 → `web_api.main()`；托盘退出（可选） |
| 4 | `build/windows/etymology_rag.spec` | **新增** | `datas` **3 条**（前端/rules/glossary）/ `excludes` / `pathex` / `console=False` / 图标 / 版本信息 |
| 5 | `build/windows/etymology_rag.iss` | **新增** | **程序包** Inno：per-user、`Compression=lzma2/max`、`SolidCompression=no`、VC++ 检测、**卸载不删 data** |
| 6 | `build/windows/etymology_rag_data.iss` | **新增** | **词库包** Inno：把 10 个库装到 `{app}\data`、**黑名单断言**（不带 `vocab_user.db`/`translation_tm.db`/`*.bak`）、卸载可选删 |
| 7 | `build/windows/make_data_version.py` | **新增**（~60 行） | 扫 `data\` 生成 `DATA_VERSION.json`（版本号/各库字节数/构建时间），**输出被 .gitignore 忽略**（在 `data/` 下） |
| 8 | `build/windows/build.ps1` | **新增** | 一条命令出两个包：`pyinstaller` → 体积报告 → 断言 `_out\EtymologyRAG\data` 不存在 → `iscc` ×2 → sha256 |
| 9 | `build/windows/version_info.txt` | **新增** | exe 版本资源（`APP_VERSION` 从 `grep "APP_VERSION = " frontend/vue_latest/js/app.js` 生成，避免不同步） |
| 10 | `build/windows/app.ico` | **新增** | 图标（`frontend/vue_latest/img/ai-icon.png` 转 ico） |
| 11 | `tests/check_packaging.py` | **新增**（~280 行） | 打包守卫，**7 节**，见下 |
| 12 | `.gitignore` | 加 4 行 | `_work/` / `_out/` / `*.exe` / `*.7z`（**`data/` 早就在第 33 行了**，见 §0.2） |
| 13 | `docs/WINDOWS_BUILD.md` | **新增** | 给"以后的我"的操作手册（怎么出包、怎么发库、常见错误码） |

**`tests/check_packaging.py` 计划 7 节（全部是**源码级静态断言** —— 这些东西运行时观察不到）：**

| 节 | 断言 | 为什么必须静态查 |
|---|---|---|
| §1 | `launcher.py` / `_stream_shim.py` 里 **0 处 `__file__`**、0 处盘符 | 与 `check_paths` §1 同一口径；新增入口最容易破这条 |
| §2 | `.spec` 的 `datas` **全部**是白名单里的路径；**且 3 条里一条 data 都没有** | "数据不进 `_internal`"是本版的结构决定，靠这条钉住 |
| §3 | `.spec` 的 `datas` 目标 == `paths.resource_path()` 的相对位置 | 压平/改名在源码模式永远看不出来，只在打包后 404 |
| §4 | `excludes` 覆盖 `nltk` / `wiktextract` / `lupa` / `joblib` / `cloudpickle` | 不排除产物凭空胖几十 MB，且要处理 lua 动态库 |
| §5 | **词库包 `.iss` 的 `[Files]` 不含** `vocab_user.db` / `translation_tm.db` / `*.bak` / `sources` / `logs` | §4.4 那个隐私事故的唯一防线 |
| §6 | 程序包 `.iss`：`PrivilegesRequired=lowest`、不含 `{pf}`、**卸载项里没有通配 `{app}`** | 防止"升级程序把 4.3 GB 词库删了" |
| §7 | 反向约束自测：① `datas` 塞一条 `../data` → §2 必红；② 词库包塞 `vocab_user.db` → §5 必红；③ `_out/` 里放个假文件 → 断言 `git status` 不认它 | 证明前 6 节不是恒真 |

外加一条**运行期**动作（不在 check_packaging 里，因为要真起进程）：
出包后跑一次「打包版冒烟」——`_out\EtymologyRAG\EtymologyRAG.exe --selftest`，
断言 `paths.describe()` 打印的 `data_root` **在 `_internal` 之外**且主库能开。

**改完必须跑**：`check_paths`（40 项，新入口最容易踩 §1）+ `check_startup_guards` +
`check_ai_modes` 108 + 无头 35 节 —— 一个都不能红。

---

## 8. 风险清单

### 8.1 高

| # | 风险 | 影响 | 缓解 |
|---|---|---|---|
| 1 | **`ETYMOLOGY_DATA_DIR` 没在 import 前设好** | 服务起得来，但所有词库都 404 —— **打包版最像"程序坏了"的一种失败** | launcher 的顺序写成硬约束：shim → 设 env → **才开始** import；`check_packaging.py` §1 断言 `setenv` 出现在第一个 `import web_api/ai_*` 之前 |
| 2 | **windowed 下 `sys.stdout = None`** → 72 处 `print()` 全炸 | **双击闪退**，无任何提示 | §7-2 的 shim，且必须在 import `web_api` 之前；验收项 §9-2 |
| 3 | 把 `vocab_user.db` / `translation_tm.db` 打进**词库包** | 每个用户继承开发者的单词本与翻译记忆（**隐私事故**），且开发机上**永远看不出来** | §4.4 + `check_packaging.py` §5/§7② 双向断言 + `.iss` 里显式 `Excludes` |
| 4 | 首次启动被 SmartScreen / 杀软拦住 | 用户以为装坏了 | README 写明；图标 + 版本资源齐全能降低误报（不消除） |
| 5 | **程序升级时把 `data\` 一起删了** | 用户丢 4.3 GB 词库（要重新下 3 GB） | 程序包卸载项不许写通配 `{app}`（`check_packaging.py` §6 钉死） |

### 8.2 中

| # | 风险 | 缓解 |
|---|---|---|
| 6 | 4.9 GB 词库包安装耗时长（压缩包解压 + 落盘），用户中途取消 | `[Files]` 把主库放最后；中途取消会回滚已写文件（Inno 默认行为），但**要测** |
| 7 | 两个包先后顺序被用户搞反（先装数据、后装程序） | 词库包 `[Code]` 里检查 `{app}\EtymologyRAG.exe` 是否存在，不存在就提示"请先装程序" |
| 8 | 冷启动 2.1 s + 杀软首扫可能 20 s+ | 浏览器轮询 60 s 超时 + 日志；不用固定 `sleep` |
| 9 | 用户机器上 5099 被别的程序占 | 5099–5199 区间扫描；全占则 MessageBox 说明 |
| 10 | 托盘依赖（`pystray`/`Pillow`）增加包体与失败面 | 第一版可以先不做托盘；`POST /api/shutdown` **不**在本分支加（业务改动） |
| 11 | Flask 开发服务器（`threaded=True`）作桌面后端 | 仅监听 `127.0.0.1`，风险可接受；**不**在本分支换 waitress（业务改动） |
| 12 | 用户在 `data\` 里手贱改名/删文件 | 启动时校验主库存在 + `db_guard` 的四层校验；报错文案指向"重装词库包"而不是 traceback |

### 8.3 已知但**不进本分支**的缺陷（按纪律回主干修）

| # | 缺陷 | 为什么要回主干 |
|---|---|---|
| 13 | **前端 Vue / Cytoscape 走 CDN**（`unpkg.com/vue@3` / `cytoscape@3.28.1`）→ **断网整站白屏**，且无头测试查不出来 | 这是**主干的功能缺陷**（离线不可用），不是打包问题。在打包分支改 = 把"桌面版才需要"的补丁留在分支里，主干永远有洞。**做法：回 `feature/morphology-databases` 把两个库 vendor 到 `frontend/vue_latest/vendor/`（顺便把 `vue.global.js` 换成 `vue.global.prod.js`，现在是开发版，多 350 KB 且带警告），提交后 merge 过来。** |
| 14 | `/api/layout` 依赖 `networkx`，而它**没装在 `venv_rag`** | 前端从没调过这个接口。要么装依赖（环境改动），要么列 `excludes`（接口 500）。**建议装**（§10-③ 已定） |

---

## 9. 验收标准（出包后逐条打勾）

### 9.1 能跑（程序侧）

| # | 判据 | 怎么测 |
|---|---|---|
| 1 | **干净机**（无 Python / 无 venv）双击 `EtymologyRAG.exe` 能起 | 虚拟机快照，或临时改名 `venv_rag` |
| 2 | 双击后 **≤ 5 s** 自动弹出浏览器首页，且 `#app` 有内容 | 秒表 + 截图 |
| 3 | 核心 12 个路由返回 200（`/api/search` `/api/word/<w>` `/api/stats` `/api/ai/status` `/api/ai/config` `/api/word/<w>/collocations` `/api/word/<w>/reference` `/api/word/<w>/wordnet` `/api/word/<w>/pron-us` `/api/degree-scale/status` `/api/translate` `/api/ask`） | 打包后跑一次 smoke 脚本 |
| 4 | **安装目录只读**（`icacls` 去掉写权限）仍能查询、写单词本、写日志 | 模拟 `Program Files` |
| 5 | 日志 / 单词本 / `ai.json` 落在 `%LOCALAPPDATA%\EtymologyRAG`，**安装目录里不多一个文件** | 树对比（`check_paths` §7 的打包版） |
| 6 | 端口 5099 被占时自动换到 5100，浏览器跟到 5100 | 先用 `python -m http.server 5099` 占住 |
| 7 | **双击两次**不会起两个进程（第二次直接开浏览器） | 任务管理器数进程 |
| 8 | **断网**能正常查词（AI 按 V11.78 的 `off` 语义报"无 AI"而不是报错） | 需先修 §8.3-13 |
| 9 | 安装包版本号 == `APP_VERSION`（exe 属性里的版本资源也一致） | `Get-Item *.exe \| % VersionInfo` |

### 9.2 数据外挂（本版新增的，必须逐条验）

| # | 判据 | 怎么测 |
|---|---|---|
| 10 | **`data_root()` 指向 `{app}\data`，不在 `_internal` 下** | `EtymologyRAG.exe --selftest` 打印 `paths.describe()`，肉眼比对 |
| 11 | **只换库不动程序**：往 `{app}\data\unified_db\` 扔一个替换版 `vocabulary.db` → 重启 → 生效，exe 一个字节没变 | `certutil -hashfile EtymologyRAG.exe SHA256` 前后比对 |
| 12 | **只换程序不动库**：重装程序包 → `data\` 的 mtime 与内容不变 | `dir /T:W data` 前后比对 |
| 13 | **升级程序后单词本还在**（`%LOCALAPPDATA%` 那个 `vocab_user.db` 没被覆盖） | 装 → 加几个词 → 重装 → 词还在 |
| 14 | **卸载程序后 `data\` 还在**（§6.4 的硬要求） | 卸载 → 看 `{app}\data` 是否仍在 |
| 15 | **没装词库时给的是人话**：只装程序包启动 → MessageBox「请先运行 EtymologyRAG-Data」 | 干净机只装程序包 |
| 16 | 词库包安装后 `{app}\data` 里**没有** `vocab_user.db` / `translation_tm.db` / `*.bak` / `sources` | `dir /b {app}\data` 逐行看 |

### 9.3 纪律（仓库侧）

| # | 判据 | 怎么测 |
|---|---|---|
| 17 | **`git status` 干净**，`data/` 与 `_out/` 不出现在任何未跟踪列表里 | `git status --short` 必须为空 |
| 18 | 分支上**没有任何 `.db`/`.exe`/`.7z`** | `git ls-files \| grep -iE '\.(db|sqlite|exe|7z)$'` 必须为空 |
| 19 | 守卫全绿：`check_packaging` 7 节 + `check_paths` 40 + `check_startup_guards` + `check_ai_modes` 108 + 无头 35 节 | 一条命令 |

---

## 10. 裁决结果（2026-10-20 你已拍板）

| # | 问题 | **结论** | 落地位置 |
|---|---|---|---|
| ① | 只读词库要不要复制到用户目录 | **不复制**。更进一步：数据整个搬出 `_internal`，装到 `{app}\data` | §4.1 / §4.3 |
| ② | `%APPDATA%` 还是 `%LOCALAPPDATA%` | **保持 `%LOCALAPPDATA%`**（只放可写四样，1 MB 级） | §4.5 |
| ③ | `networkx` 装还是排除 | **装**（2 MB，`/api/layout` 不 500） | §1.1 / §8.3-14 |
| ④ | 单包 / 分卷 / 两个包 | **两个包**：程序包 ≈ 55 MB + 词库包 ≈ 4.9 GB | §6.2 |
| ⑤ | 数据进 exe 还是 exe 旁边（本轮新增） | **exe 旁边**。靠 `ETYMOLOGY_DATA_DIR` 接线，**不改业务代码** | §3.1 / §4.1 |
| ⑥ | 数据进不进 git（本轮新增） | **永不进**。代码进分支，数据只跟安装包走 | §0.2 |

仍需要你许可的两个**环境动作**（会改环境，不改代码）：

- `pip install pyinstaller`（进 `venv_rag`，**不重建** venv）；
- 安装 Inno Setup 6（`winget install JRSoftware.InnoSetup` 或你去官网下 5 MB 安装包）。

---

## 11. 我不要做的事（避免越界）

- ❌ 不在本分支改 `web_api.py` 的任何一行既有逻辑（`paths.py` 只**加**一个 `app_dir()`）
- ❌ 不在本分支改前端（CDN 本地化属于主干修复，见 §8.3-13）
- ❌ 不在本分支加新路由（如 `/api/shutdown`）
- ❌ **不把 `data/` 提交进 git**（§0.2）—— 任何形态都不行，包括"临时打个包方便测"
- ❌ 不动 `main` 分支
- ❌ 不重建 `venv_rag`
- ❌ 不建 Android 分支（等 Windows 出包之后）

---

**下一步**：按 §7 的顺序开工，第一批只做**骨架三件套**（`paths.app_dir()` +
`_stream_shim.py` + `launcher.py`），跑通"源码模式下 `python launcher.py` 能起服务并开浏览器"，
再进 `.spec` / 两个 `.iss`。每做完一批我跑一遍守卫再报。

**还没解决、但记在这里的两件事**：

1. **`DATA_VERSION.json` 归谁** —— 它让"用户装的是哪一版库"可对账（主库**没有** meta 表，
   `collocations.db` 有 `meta` 但 `vocabulary.db` / `word_family.db` 都没有）。
   我倾向**回主干**做一个更正规的版本表，而不是在打包分支加 sidecar。
2. **前端 CDN**（§8.3-13）—— 要不要我现在切回主干先修掉？修完 merge 过来，
   否则打包出来是个"断网白屏"的桌面版，装它没有意义。

---

## 12. 落地记录（2026-10-21 实测，不是估计）

§7 的第 1～6 项已经写完并跑通，第 7 项（`check_packaging.py`）还没做。

### 12.1 实际数字（全部是这台机器上跑出来的）

| 项 | 估计值（本文件 §2/§6） | **实测** |
|---|---|---|
| PyInstaller 构建耗时 | — | **52.6 s** |
| onedir 产物 | ≈ 55 MB | **28 MB**（`_internal` 20 MB） |
| 程序安装包 | ≈ 25–30 MB | **14.9 MB**（lzma2/max，编译 9.6 s） |
| exe 版本资源 | 待定 | **`11.79`**，由 `.spec` 从 `app.js` 的 `APP_VERSION` 生成 |

### 12.2 打包版实测（不是"应该能跑"）

```
EtymologyRAG.exe --selftest
  frozen                     True
  resource_root              ...\_out\EtymologyRAG\_internal
  data_root                  ...\_out\EtymologyRAG\data          ← 在 _internal 之外 ✓
  main_db_exists             True（4,533,858,304 B）
  DATA_DIR_OK                OK
```

真起服务（`--port 5200 --no-browser`）后：

| 端点 | 结果 |
|---|---|
| `GET /` | 200 |
| `GET /api/word/test` | 200，返回完整词条 JSON（读的是外挂词库） |
| `GET /api/search?q=etymology` | 200，`{"words":["etymology","etymologyless"]}` |
| `GET /api/ai/status` | 200，`active=local`，带完整 `chain` |

### 12.3 词库包的隐私白名单是**验证过的**，不是"看着像"

真编译 4.5 GB 太慢，所以造了一份 1 KB × 9 的桩目录，**并且故意在里面放了
`vocab_user.db` 和 `translation_tm.db`**，再编译一次。结果清单里只有：

```
unified_db\vocabulary.db
ecdict.db / collocations.db / word_family.db / oewn.db
wordfreq.db / cmudict.db / polarity.db / degree_scale.db
DATA_VERSION.json
```

两个"绝不能带"的文件**一次都没出现** —— 白名单制在真实编译里成立。

### 12.4 程序包也验证了"不会把词库带进去"

编译程序包时，`_out\EtymologyRAG\data` 还挂着一个指向 4.5 GB 仓库词库的目录联接，
产物仍然只有 **14.9 MB** —— 说明 `Excludes: "data\*"` 这条兜底是真的在起作用。

### 12.5 这一轮踩到的三个坑（都已在代码里注释）

1. **`.iss` 的续行不能以 `#` 开头。**
   `MsgBox('…' + #13#10 +` 折行后第二行以 `#13#10` 起头，ISPP 把行首 `#` 当成预处理器指令，
   报 `Unknown preprocessor directive.X`，而且**报的是折行后那一行**，看着像语法没错的地方。
   → 判据：`grep -n "^[[:space:]]*#" *.iss`，除 `#define/#if/#error` 外必须为空。
2. **`.iss` 必须是 UTF-8 **带 BOM**。** 不带 BOM 时 Inno 6 按 ANSI 读，中文全变乱码
   （而编译不一定报错）。
3. **窗口版 exe 从终端启动时 `sys.stdout` 不是 `None`**（终端/管道给了有效句柄），
   所以 `--selftest` 在 bash 里能直接看到输出；**双击**运行时才会走 `console.log`。
   排查"双击没反应"要看 `%LOCALAPPDATA%\EtymologyRAG\logs\console.log`。

### 12.6 还没做的（下一步）

| # | 事 | 为什么还没做 |
|---|---|---|
| 1 | `tests/check_packaging.py`（7 节） | 需要先有产物才能写"断言产物形状"的检查 |
| 2 | 词库包**真**编译（4.5 GB） | 预计 5–15 分钟 + 3 GB 磁盘，出包时再跑一次即可 |
| 3 | `build/windows/build.ps1` 一把梭 | 目前两条命令够用，等 check_packaging 写完一起做 |
| 4 | `DATA_VERSION.json` 生成脚本 | 归属待定（见 §10 末尾），倾向回主干做 |
| 5 | 托盘退出 | 第一版先用"任务管理器 + README 说明"，见 §5.4 |

### 12.7 V11.80 重新打包（前端离线化合入后，2026-10-21 05:06）

合入 `feature/morphology-databases` 的 V11.80（Vue / Cytoscape 从 unpkg 落到
`frontend/vue_latest/vendor/`）之后重打一遍，产物从 104 → **110 个文件**、
安装包 14.9 → **15.0 MB**：

| 项 | V11.79 | V11.80 |
|---|---|---|
| PyInstaller 用时 | 52.6 s | 46.8 s |
| `_internal` 文件数 | 104 | **110**（+6：2 个 js + 2 份 MIT 全文 + `MANIFEST.json` + `README.md`） |
| `_internal` 体积 | 20 MB | 20.1 MB（21,066,642 B） |
| exe | 7,977,648 B | 7,977,636 B |
| 安装包 | 15,595,762 B | **15,746,411 B**（+147 KB） |
| `--selftest` | `DATA_DIR_OK OK` | `DATA_DIR_OK OK`（`data_root` 仍在 `_internal` 之外） |

三条新证据（都是量出来的，不是「看着对」）：

1. `/vendor/vue.global.prod.js` 回 **170,605 B**、`/vendor/cytoscape.min.js` 回 **365,827 B**，
   与磁盘字节数**逐个一致** —— Flask 没做压缩/改写，哈希契约在打包版里同样成立。
2. 打包版断网渲染（`--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"`）：
   dump **9,662 B**、`data-v-app` 出现 **1 次**、残留 `{{` **0 处**、console **零报错**，
   与源码模式跑出来的数字完全一致。
3. `/api/word/test`、`/api/search?q=test`、`/api/ai/status` 全 **200**（词库用 `--data-dir`
   指向仓库那份 4,533,858,304 B 的主库）。

⚠️ **新坑：PyInstaller 的 `COLLECT` 会先删输出目录，而这个删除会撞上批量删除闸门。**
它打的是 `Removing dir ..._out\EtymologyRAG`，121 个文件、阈值 50 →
`safe-delete` 要求逐条确认，命令以非 0 退出，但**报错行埋在 200 行 INFO 中间**
（`[safe-delete][SAFE_DELETE_BULK_CONFIRM_REQUIRED]`），第一眼只会看到
「EXE 阶段明明成功了，怎么没有包」。
→ 处置：**先 `move` 再打**，不要 `rm`：

```bat
move build\windows\_out\EtymologyRAG build\windows\_work\old_EtymologyRAG_v1179
```

`_work\` 已在 `.gitignore` 里，旧包留着可回退，也不用申请删除授权。

小坑：Inno Setup 选「仅为我安装」时 `ISCC.exe` 在 `%LOCALAPPDATA%\Programs\Inno Setup 6\`，
不在 `%ProgramFiles(x86)%` —— README 第 5 节已把两条路径都写上。
