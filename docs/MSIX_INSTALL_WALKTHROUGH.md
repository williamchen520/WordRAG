# MSIX 安装手把手：目录在哪、命令行怎么开、每条命令在干什么

> 适用 **V11.91**（2026-10-21）· 读者：**没碰过命令行的人**，或者要一步一步教别人装的人。
> 相关文档：`INSTALL_AND_USAGE.md`（全部三条路线的总览）· `MSIX_PACKAGING.md`（打包与签名）·
> `MSIX_BUILD_GUIDE.md`（怎么把包打出来）。
>
> **读法**：§1–§2 讲"东西都在哪个目录、那目录是谁的"；§3 教你怎么把命令窗口打开；
> §4–§5 把每条命令**拆成一个词一个词**解释；§6–§8 是装完确认、数据在哪、卸载。
> 只想照抄命令 → 直接看 **§9 一页速查卡**。

---

## 0. 三句话说完

1. 你要装的是**一个文件**：`EtymologyRAG_11.91.0.0_x64-withdata.msix`（891.6 MiB）。词库在这个文件里面，装完就能用。
2. 装完**程序本体**落在 `C:\Program Files\WindowsApps\...`——那是**系统管的只读目录**，你不用进去，从开始菜单点图标就行。
3. 你的**单词本 / 日志 / AI 配置**落在 `%LOCALAPPDATA%` 下——那是**你自己的目录**，卸载会一起清掉，所以卸载前要先导出单词本。

---

## 1. 先把"路径"这个词讲清楚（只讲这次用得上的）

Windows 里的路径，就是"从哪儿开始、一层层往里走"。看懂下面这张表，后面所有命令都能读懂。

| 写法 | 意思 | 例子 |
|---|---|---|
| `F:\` | **盘符**，一块磁盘的最外层 | `F:\etymology-rag` |
| `\` | 往下进一层 | `build` 里的 `windows` → `build\windows` |
| `..` | **往回退一层** | `build\windows\..\..` 就是仓库根 |
| `.`（或 `.\`） | 当前这一层 | `.\install_dev.ps1` = 这里面的这个脚本 |
| 以盘符开头，如 `F:\...` | **绝对路径**：跟你站在哪无关 | `F:\etymology-rag\README.md` |
| 不以盘符开头，如 `build\...` | **相对路径**：跟着"你当前站在哪个目录"走 | `build\windows\msix\install_dev.ps1` |
| 路径里有空格 | **必须加引号**，否则空格会把路径断成两截 | `"C:\Program Files\WindowsApps"` |

⚠️ 十条"命令跑不动"里有九条是最后两行：**站错目录**（相对路径对不上）、**忘了引号**。

---

## 2. 五个目录：各自是谁的、干什么的、能不能删

装这一套东西，一共只会碰到五个目录。先认识它们，后面就不会糊涂。

| 代号 | 真实路径（示例） | 这是**谁的**目录 | 什么时候出现 | 能删吗 |
|---|---|---|---|---|
| ① 仓库 | `F:\etymology-rag` | **你的**（你解压/克隆代码的地方） | 下载代码时 | 别删，删了要重下 |
| ② 产物 | `<仓库>\build\windows\_out\msix\` | **打包脚本**产出的 | 打完包 | 可删，删了要重打 |
| ③ 证书 | `<仓库>\build\windows\_work\msix\devcert\` | **打包脚本**产出的 | 打完包 | **别删**，删了已装的包下次升级要重新信任 |
| ④ 安装目录 | `C:\Program Files\WindowsApps\EtymologyRAG.Desktop_11.91.0.0_x64__<一堆字母>\` | **Windows 的**（系统安装服务写进去，只读） | 装包成功之后 | 只能通过"卸载"删 |
| ⑤ 用户数据 | `%LOCALAPPDATA%\EtymologyRAG\`，MSIX 下多半被转到 `...\Packages\<包族名>\LocalCache\Local\EtymologyRAG\` | **你自己的**（程序运行时写） | 第一次启动之后 | 可以删，但单词本会没 |

> 你的仓库不一定在 `F:` 盘。要确认：打开那个文件夹，**点一下地址栏**，路径就变成可复制的文字（Ctrl+C）。

### 2.1 ① 仓库目录长什么样（只列这次用得上的）

```
F:\etymology-rag\                     ← ① 仓库根，命令里的 cd 就是站到这
├── README.md
├── docs\                             ← 文档（就是你现在看的这份）
│   └── INSTALL_AND_USAGE.md
├── data\                             ← 源码模式用的词库（分发时不带，太大）
└── build\windows\                    ← 交付层的全部脚本
    ├── make_msix.py                  ← 打包脚本（打 .msix 用它）
    ├── build_app.py                  ← 先冻结成 exe 用它
    ├── msix\
    │   ├── AppxManifest.xml.in       ← 包的"身份证"模板
    │   ├── identity.json             ← 包名、发布者，唯一来源
    │   └── install_dev.ps1           ← **你要跑的就是这个安装脚本**
    ├── _out\msix\                    ← ② 打好的 .msix 放这
    └── _work\msix\devcert\           ← ③ 自签证书放这
```

### 2.2 ② 产物目录：你要装的那个文件

```
F:\etymology-rag\build\windows\_out\msix\
├── EtymologyRAG_11.91.0.0_x64-withdata.msix   ← 891.6 MiB，**推荐装这个**（词库在包里）
├── EtymologyRAG_11.91.0.0_x64.msix            ← 18.7 MiB，只有程序，词库要另装
└── EtymologyRAG_11.8x.0.0_x64.msix            ← 历史版本，可以不管
```

文件名怎么读：`EtymologyRAG` 程序名 · `11.91.0.0` 版本 · `x64` 64 位 · `withdata` 带词库。

### 2.3 ④ 安装目录：装完之后里面是什么（**实测自包内结构**）

装上之后，`Get-AppxPackage` 会告诉你一个 `InstallLocation`，它的结构是固定的：

```
C:\Program Files\WindowsApps\EtymologyRAG.Desktop_11.91.0.0_x64__<发布者哈希>\
├── AppxManifest.xml          ← 给 Windows 看的"身份证"（不是给你点的）
├── AppxBlockMap.xml          ← 每个文件的校验清单
├── AppxSignature.p7x         ← 签名，用自签那张证书签的
├── [Content_Types].xml
├── LICENSE.txt
├── Assets\                   ← 开始菜单里那三个图标（png）
├── AppxMetadata\CodeIntegrity.cat
└── EtymologyRAG\             ← **你真正要用的东西全在这一层**
    ├── EtymologyRAG.exe      ← 主程序（开始菜单点开的就是它）
    ├── _internal\            ← Python 运行时 + 依赖 dll + 前端页面（114 个文件）
    └── data\                 ← 词库（只有 -withdata 的包才有）
        ├── DATA_VERSION.json          ← 词库清单：9 个库的字节数与 sha256
        ├── unified_db\vocabulary.db   ← 主库，4.23 GiB，238 万词条
        ├── cmudict.db                 ← 发音词典
        ├── collocations.db            ← 搭配
        ├── degree_scale.db            ← 程度级阶
        ├── ecdict.db                  ← 英汉释义
        ├── oewn.db                    ← Open English WordNet
        ├── polarity.db                ← 情感极性
        ├── word_family.db             ← 词族
        └── wordfreq.db                ← 词频
```

记两个位置就够，加起来一共九层里的一层：

- 程序：`<InstallLocation>\EtymologyRAG\EtymologyRAG.exe`
- 词库：`<InstallLocation>\EtymologyRAG\data\unified_db\vocabulary.db`

`<InstallLocation>` 那串不用背，`Get-AppxPackage` 一条命令就能问出来（§6.1）。

---

## 3. 怎么打开命令行（Windows 上没有"命令行"图标，要这样找）

### 3.1 开一个**管理员**窗口

装 MSIX 自签包必须用管理员：证书要写进**机器级**的证书库，普通权限写不进去。

- **Win11**：右键点「开始」按钮（或按 `Win + X`）→ 菜单里选 **「终端(管理员)」** → 弹出的确认框点「是」。
- **Win10**：同上，菜单里叫 **「Windows PowerShell(管理员)」**。
- 菜单里找不到？**开始菜单 → 直接输入 `powershell`** → 在「Windows PowerShell」上**右键** → **「以管理员身份运行」**。

窗口标题栏会带「管理员」三个字。装完可以直接关掉它，以后用不上。

### 3.2 怎么确认自己真的是管理员

标题栏有「管理员」就够了。想要硬证据，敲这一行：

```powershell
whoami /groups | findstr /i "S-1-16-12288"
```

有输出 = 高完整性 = 管理员；一行都没有 = 你现在不是管理员，重开一个窗口。

### 3.3 窗口里怎么操作

- 提示符长这样：`PS C:\WINDOWS\system32>`。开头的 `PS` 表示"你在 PowerShell 里"，后面是**你当前站的目录**（所以它是会变的）。
- **粘贴**：直接**右键**；或 `Ctrl + V`；或 `Ctrl + Shift + V`。
- **执行**：回车。
- **复制**：用鼠标选中文字，然后按 `Ctrl + C` 或回车。
- 一条命令执行完才会出现下一个提示符。**提示符没回来 = 还在干活**（装 891 MB 的包要等一会儿），这时别重复按回车。

### 3.4 ⚠️ 别用 `cmd`（黑底、`C:\>` 那个）

`Add-AppxPackage`、`Import-Certificate`、`Get-AppxPackage`、`Get-ChildItem` 全是 **PowerShell 专有命令**，
`cmd` 一个都不认识，只会回你一句「不是内部或外部命令」。这是新手最常见的一次卡壳。

---

## 4. 安装命令：一个字一个字拆开

### 4.1 第一步：站到仓库目录

```powershell
cd F:\etymology-rag
```

| 这一段 | 是什么 | 说明 |
|---|---|---|
| `cd` | change directory，进入某个目录 | 回车后提示符会变成 `PS F:\etymology-rag>`，说明站对了 |
| `F:\etymology-rag` | **绝对路径**（从盘符开始） | 换成你自己的仓库路径。不用先敲 `F:`，`cd` 一条就切盘 |

回车后如果提示符**没变**，说明路径打错了（比如盘符不对），看窗口里的红字。

### 4.2 第二步：那一行安装命令

```powershell
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1
```

| 这一段 | 是什么 | 少了它会怎样 |
|---|---|---|
| `powershell` | 启动**一个新的** PowerShell 进程 | 直接敲脚本名也行，但那样 `-ExecutionPolicy` 就带不上了 |
| `-ExecutionPolicy Bypass` | **只对这个新窗口生效**：允许跑脚本 | 报「无法加载文件 …install_dev.ps1，因为在此系统上禁止运行脚本」（系统默认禁止运行 .ps1） |
| `-File` | 告诉它"后面那串是一个脚本文件"，不是一条命令 | 它会把路径当成命令去执行，报「无法将 … 识别为 cmdlet」 |
| `build\windows\msix\install_dev.ps1` | 脚本文件路径，**相对你当前站的目录** | 站错目录 → 报「找不到路径」。这就是 §1 那张表最后两行的意义 |

两点要说清：

- `Bypass` **不改你机器上的任何设置**。它是"这一条命令、这一次"的豁免。永久改那是 `Set-ExecutionPolicy`，我们不那么干。
- 这一行里**唯一跟着你站哪走**的，就是 `build\...` 那一段。脚本内部用 `$PSScriptRoot` 自己算出仓库根（往上三层），所以它不看你站在哪。

### 4.3 不想先 `cd`：用绝对路径（推荐给"复制粘贴党"）

```powershell
powershell -ExecutionPolicy Bypass -File "F:\etymology-rag\build\windows\msix\install_dev.ps1"
```

加引号是为了以后路径里有空格也不会断（比如放在 `D:\我的 项目\`）。

### 4.4 想指定装哪个包 / 用哪张证书

```powershell
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1 `
  -Package build\windows\_out\msix\EtymologyRAG_11.91.0.0_x64-withdata.msix
```

| 这一段 | 是什么 |
|---|---|
| 行尾的 `` ` `` （反引号） | PowerShell 的"这一行还没写完，下一行接着"。粘成一行、去掉反引号效果一样 |
| `-Package <路径>` | **脚本自己的参数**（不是 `powershell` 的），对应 `install_dev.ps1` 第 33–36 行的 `param()` |
| `-Cert <路径>` | 同上，指定用哪张 `.cer` |

⚠️ **不指定 `-Package` 时，脚本挑的是 `_out\msix` 下"最新修改"的那个 `.msix`**（会排除 `-unsigned`）。
现在最新的是 `-withdata`，所以默认就是对的。但如果你之后**又重打了那个 18.7 MiB 的包**，被挑中的就换成它了——
症状是"装上了，但一启动说没词库"。想稳就显式写 `-Package`。

---

## 5. 脚本内部真正干的两件事（每条也拆开）

窗口里你会先看到它打印「包：」「证书：」两行，然后是两个步骤。

### 5.1 第 [1/2] 步：把证书的**公钥**放进"受信任人"

```powershell
Import-Certificate -FilePath build\windows\_work\msix\devcert\EtymologyRAG-dev.cer `
  -CertStoreLocation Cert:\LocalMachine\TrustedPeople
```

| 这一段 | 是什么 | 为什么 |
|---|---|---|
| `Import-Certificate` | 把一个证书**文件**装进 Windows 的证书库 | 不装，Windows 就认为这个包是"未受信任"的，安装会被拒 |
| `-FilePath ...EtymologyRAG-dev.cer` | 证书文件，920 字节 | `.cer` 里**只有公钥**。验签只需要公钥 |
| `-CertStoreLocation` | 装到哪个"柜子" | —— |
| `Cert:\LocalMachine\TrustedPeople` | 看起来像路径，**它确实是路径**，只是"盘符"是 `Cert:` | PowerShell 把证书库也做成了一块盘，跟 `C:` 一样可以 `Get-ChildItem` 浏览 |
| └ `LocalMachine` | **本机**（这一台机器上所有用户共用） | 所以要管理员。改成 `CurrentUser` 就只对你这个账户生效 |
| └ `TrustedPeople` | "受信任人"这个柜子 | 旁加载自签包，微软给的标准做法就放这里（`受信任的根证书颁发机构` 是给 CA 根用的，别放） |

私钥始终留在打包那台机器的当前用户证书库里，**不进包、不进仓库**（仓库的 `.gitignore` 挡着 `dbkey.hex` 与 `build\private\`）。

### 5.2 第 [2/2] 步：把包交给系统的"应用部署服务"

```powershell
Add-AppxPackage -Path build\windows\_out\msix\EtymologyRAG_11.91.0.0_x64-withdata.msix
```

- 它干的事：**校验签名 → 解包 → 把文件写进 `C:\Program Files\WindowsApps\...` → 注册开始菜单图标 + 注册命令别名**。
- `-Path` 后面就是那个 891.6 MiB 的文件。
- **这一步会慢**：891.6 MiB 要解开成 4.57 GiB。半分钟到几分钟都正常，`-withdata` 尤其别以为卡死。
- 这里**不需要** `-Force`，也不需要 `-AllowUnsigned`（那是给未签名包的，见 `INSTALL_AND_USAGE.md` §1.4）。

### 5.3 装完脚本会自己核对

```powershell
Get-AppxPackage -Name EtymologyRAG.Desktop
```

- `-Name` 用的是**包名** `EtymologyRAG.Desktop`（`build\windows\msix\identity.json` 里的 `"name"`），
  不是开始菜单上显示的 `EtymologyRAG`。少写 `.Desktop` 就查不到，会误以为没装上。
- 脚本拿到结果还会再判一次空，查不到直接报错 —— 所以它说「装好了」，就是真装上了。

---

## 6. 装完怎么确认（三条命令 + 输出怎么读）

### 6.1 装没装、什么版本、装在哪

```powershell
Get-AppxPackage EtymologyRAG.Desktop | Select-Object Name, Version, InstallLocation
```

| 这一段 | 是什么 |
|---|---|
| `Get-AppxPackage EtymologyRAG.Desktop` | 从"已安装应用"清单里挑出这个包 |
| `\|`（竖线，管道） | 把左边**查到的结果**交给右边去处理 |
| `Select-Object Name, Version, InstallLocation` | 只显示这三列，别的一堆噪音砍掉 |

期望看到（`InstallLocation` 那串每台机器不同，正常）：

```
Name              Version    InstallLocation
----              -------    ---------------
EtymologyRAG.Desktop 11.91.0.0 C:\Program Files\WindowsApps\EtymologyRAG.Desktop_11.91.0.0_x64__xxxxxxxx
```

### 6.2 `WindowsApps` 那个目录为什么"点不进去"

你双击 `C:\Program Files\WindowsApps` 大概率会弹**「你当前无权访问该文件夹」**——**这不是装失败**。
那个目录的属主是 `NT SERVICE\TrustedInstaller`，默认 ACL 不给普通账户浏览，这是系统的设计（防止程序被随手改掉，改了签名就废了）。

想看里面有什么，用**只读**命令看，别去改权限：

```powershell
Get-ChildItem "$((Get-AppxPackage EtymologyRAG.Desktop).InstallLocation)\EtymologyRAG"
```

| 这一段 | 是什么 |
|---|---|
| `( ... )` | 先把括号里的命令跑完，得到一个"包对象" |
| `.InstallLocation` | 取这个对象的 `InstallLocation` 属性（就是 §2.3 那个 `<InstallLocation>`） |
| `"..."` 里的 `\EtymologyRAG` | 再往下走一层，进主程序那一层 |

应该看到三样：`EtymologyRAG.exe`、`_internal`、`data`（装的是 `-withdata` 才有 `data`）。

### 6.3 怎么启动

三种，效果一样：

1. **开始菜单**搜 `EtymologyRAG` → 点图标（最省事）。
2. **任意终端**里敲：

   ```powershell
   EtymologyRAG.exe
   ```

   为什么敲个名字就能跑？装包时清单里注册了**命令别名**（`appExecutionAlias`），系统在
   `%LOCALAPPDATA%\Microsoft\WindowsApps\` 放了一个 0 字节的"门牌"，那个目录默认在 `PATH` 上。
   想知道门牌在哪：

   ```powershell
   Get-Command EtymologyRAG.exe
   ```

   > ⚠️ 别用 `where EtymologyRAG.exe`：在 PowerShell 里 `where` 是 `Where-Object` 的别名，
   > 会报「缺少参数」。要用就写全 `where.exe EtymologyRAG.exe`。

3. 开始菜单 → 右键图标 → **固定到任务栏**，以后一键开。

启动后**默认浏览器自动打开** `http://127.0.0.1:5099/`（被别的程序占了就往 5100、5101 找，最多到 5199）。
**已经开着一份时再点图标不会起第二份**，而是把浏览器送到已经跑着的那一份。

想手动控制：`EtymologyRAG.exe --port 5100`、`EtymologyRAG.exe --no-browser`。

---

## 7. 你的数据写在哪（MSIX 的"重定向"）

### 7.1 一句话

程序内部写的还是 `%LOCALAPPDATA%\EtymologyRAG\...`，但 **MSIX 打包的软件在"写"的时候，系统会把它换成包自己的目录**。
所以：**读**的时候两边合在一起看，**写**的时候落进包的 `LocalCache`。程序自己感觉不到，功能不受影响。

```
程序以为它在写：   %LOCALAPPDATA%\EtymologyRAG\logs\console.log
                              │
                              │  MSIX 打包应用的写入被系统替换
                              ▼
文件实际落在：     %LOCALAPPDATA%\Packages\EtymologyRAG.Desktop_<发布者哈希>\
                     └── LocalCache\Local\EtymologyRAG\logs\console.log
```

### 7.2 不用猜，一条命令问出包族名

```powershell
$p = (Get-AppxPackage EtymologyRAG.Desktop).PackageFamilyName
```

`$p` 就是 `EtymologyRAG.Desktop_<发布者哈希>` 这一串（`$` 开头的是"起个名字存起来"，后面可以直接用）。

### 7.3 日志到底落在哪一个（两个候选各查一次）

```powershell
Test-Path "$env:LOCALAPPDATA\Packages\$p\LocalCache\Local\EtymologyRAG\logs\console.log"
Test-Path "$env:LOCALAPPDATA\EtymologyRAG\logs\console.log"
```

哪一行回 `True`，日志就在那边。然后直接打开那个文件夹：

```powershell
explorer "$env:LOCALAPPDATA\Packages\$p\LocalCache\Local\EtymologyRAG\logs"
```

- `$env:LOCALAPPDATA` 就是"**变量版**的目录"，和 `%LOCALAPPDATA%` 是一回事，只是 PowerShell 里这么写。
  想看它到底指哪：

  ```powershell
  $env:LOCALAPPDATA
  ```

- `Test-Path` = "这个路径存不存在"，回 `True` / `False`，不会改任何东西。

### 7.4 最省事的办法：让程序自己说

```powershell
EtymologyRAG.exe --selftest
```

⚠️ 这是 **GUI 版（没有控制台）**，输出**不进终端**，它写进日志文件。所以顺序是：先按 §7.3 找到 `console.log`，再看里面这两行：

```
user_dir                   ...
log_dir                    ...
```

这两行是程序**自己认为**的位置。注意：既然是"写入被系统替换"，`user_dir` 打印的可能仍是老路径（`%LOCALAPPDATA%\EtymologyRAG`），
而文件物理上躺在 `LocalCache` 里——这正是"虚拟化对程序透明"的正常表现，不是 bug。

### 7.5 `%LOCALAPPDATA%` 是什么

- 它是**代字号**，不是一个真叫 `%LOCALAPPDATA%` 的文件夹。实际展开是 `C:\Users\<你的用户名>\AppData\Local`。
- 为什么用它、不用 `%APPDATA%`：`%APPDATA%` 是"漫游"目录，域账户会把它同步到服务器——
  4.5 GB 词库和日志不该跟着同步（`web_service/paths.py` 第 33–37 行写明了这个理由）。
- 在资源管理器里看它：**地址栏直接输入 `%LOCALAPPDATA%` 回车**。`AppData` 默认是隐藏的，不要去"显示隐藏文件"里翻。

### 7.6 这条**还没在真机上验证过**

写入重定向是 MSIX 的标准行为，本项目也按这个形状做过模拟量测（`tests/measure_sandbox_paths.py`，10/0 全过），
但**还没有在真正装好的包上跑过**。你装的时候如果发现落点跟 §7.1 不一样，请告诉我，我把这一节改成实测结论。

---

## 8. 卸载 / 撤销信任 / 彻底清干净

### 8.1 卸载

```powershell
Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage
```

| 这一段 | 是什么 |
|---|---|
| `Get-AppxPackage EtymologyRAG.Desktop` | 找到这个包 |
| `\|` | 把包**对象**交给右边 |
| `Remove-AppxPackage` | 卸载。它要的是"包对象"或"包全名"，直接给 `EtymologyRAG.Desktop` 会说不认识——所以要写成管道 |

`-withdata` 卸载后，**那 4.57 GiB 词库跟着一起消失**（这是"词库进包"换来的实际好处：
旧的"程序进包、词库另装"装法，卸载会剩 4.57 GiB 在用户目录）。

⚠️ **但 §7.1 那个 `LocalCache` 也会跟着删**——里面是你的单词本和日志。
**卸载前先导出单词本**：右栏「单词本」→ 导出；或者直接把 `vocab_user.db` 拷走。

### 8.2 撤销信任（可选）

```powershell
Get-ChildItem Cert:\LocalMachine\TrustedPeople |
  Where-Object Subject -like '*EtymologyRAG*' | Remove-Item
```

- `Cert:` 又是那块"证书盘"；`Get-ChildItem` 列出"受信任人"里的所有证书；
- `Where-Object Subject -like '*EtymologyRAG*'` 只挑主题里带 EtymologyRAG 的那一张；
- `Remove-Item` 删掉。

撤销之后**已装好的程序照常能跑**，只是下次装包/升级前得重新信任一次。

### 8.3 可能剩下的残留

| 残留 | 什么时候留下 | 怎么清 |
|---|---|---|
| `%LOCALAPPDATA%\EtymologyRAG\`（可能含 4.57 GiB 的 `data\`） | 装过**不含词库**的 `-x64.msix`，或装过 exe 版 | 确认没有 MSIX 正在用它之后手动删 |
| `%LOCALAPPDATA%\Programs\EtymologyRAG\` | 装过 Inno 的两个 exe | 控制面板 → 卸载程序 |
| `build\windows\_out\` 里的旧版 `.msix` | 每次重打包 | 可删，不影响运行 |
| `build\windows\_work\msix\devcert\` | 打包时生成 | **别删**，删了下次升级要重新信任一次 |

---

## 9. 一页速查卡（照抄即可）

```powershell
# ① 管理员窗口：Win+X → 「终端(管理员)」/「Windows PowerShell(管理员)」
cd F:\etymology-rag
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1

# ② 确认装上了
Get-AppxPackage EtymologyRAG.Desktop | Select-Object Name, Version, InstallLocation

# ③ 启动：开始菜单搜 EtymologyRAG；或在任意终端敲
EtymologyRAG.exe

# ④ 自检（输出进日志，不进终端）
EtymologyRAG.exe --selftest
$p = (Get-AppxPackage EtymologyRAG.Desktop).PackageFamilyName
Get-Content "$env:LOCALAPPDATA\Packages\$p\LocalCache\Local\EtymologyRAG\logs\console.log" -Tail 40

# ⑤ 卸载（卸载前先导出单词本）
Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage
```

自检那 40 行里，**这四行是验收标准**：

```
data_source                found
data_candidates            <程序目录>\data | ...      ← 第一项必须是程序目录
data_integrity             ok(9/9, 4.57 GB, data=2026.11)
DATA_DIR_OK                OK
```

---

## 10. 这些路径在代码里是哪一行（给维护者）

| 你在文档里看到的路径 | 谁决定的 | 代码位置 |
|---|---|---|
| `<仓库>\` | 人（你 clone 在哪） | —— |
| `_out\msix\`、`_work\msix\devcert\` | `make_msix.py` 的常量 | `build/windows/make_msix.py` 顶部 |
| 包名 `EtymologyRAG.Desktop`、发布者 | `identity.json`（**唯一来源**） | `build/windows/msix/identity.json` |
| 包内 `EtymologyRAG\` 这一层 | 清单里的 `Executable="EtymologyRAG\EtymologyRAG.exe"` | `build/windows/msix/AppxManifest.xml.in` |
| 包内 `<exe 同层>\data\` | `stage()` 的 `app_prefix + DATA_HEAD` | `build/windows/make_msix.py` `stage()` |
| **词库落在哪个目录**（候选 0/1/2） | `data_candidates()` | `web_service/launcher.py` 第 161–169 行 |
| **用户数据**（日志 / 单词本 / ai.json） | `user_dir()` / `log_dir()` / `user_db()` | `web_service/paths.py` 第 144–204 行 |
| 只监听 `127.0.0.1` | Flask 启动参数 | `web_service/web_api.py` |
