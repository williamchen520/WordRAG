# MSIX 安装：从 `D:\RAG` 开始，一步一步来

> **产品名是 EngNet**（V11.96 起）；包文件名仍是 `EtymologyRAG_*`，那是内部标识，不影响安装。

> 适用 **V11.96** · 读者：**没开过命令行的人**（或者要把步骤念给家人听的人）。
> 相关：`INSTALL_AND_USAGE.md`（三条安装路线全景）· `MSIX_PACKAGING.md`（签名与打包）·
> `MSIX_BUILD_GUIDE.md`（怎么把包打出来）。
>
> **本文的前提**：你手上有一个文件夹，路径是 `D:\RAG`，里面躺着安装包。
> 你不知道什么是"命令行"，也不打算知道。全文按这个前提写。
> 想直接照做 → §11 一页速查卡；遇到陌生的词 → §1。

---

## 0. 装完会发生什么：一张图

```
你现在有：  D:\RAG\EtymologyRAG_11.101.0.0_x64-withdata.msix    ← 892 MiB 的一个文件
                        │
                        │  双击 → 点「安装」   （或者两句命令，见 §5）
                        ▼
装完变成：  C:\Program Files\WindowsApps\EtymologyRAG.Desktop_<一串字母>\
              └── EtymologyRAG\        ← 程序在这儿，4.57 GiB，含 9 个词库
                        │
                        ▼
以后用法：  开始菜单搜 EtymologyRAG → 点图标 → 浏览器自动打开查词页面
```

三句要紧的：

1. **装完占的是 C 盘 4.57 GiB，不是 D 盘。** 包放在 D 盘只是"从哪儿拿的"，装进去的位置由 Windows 决定（`C:\Program Files\WindowsApps`）。**C 盘请留出至少 6 GiB**（装的过程中还要临时空间）。
   MSIX 没有"选择安装目录"这一步——清单里根本没有这个选项，谁做的包都改不了。
   **C 盘实在放不下，就换 exe 那条路**：`EtymologyRAG-Setup-11.101.0.0.exe` 的向导第二步能选
   `D:\RAG`，随后的词库包会读这个位置，把 4.57 GB 也放到 `D:\RAG\data`。
   两条路功能一样，区别只在"谁签名、装到哪"（见 `INSTALL_AND_USAGE.md` §0、§2）。
2. **装完不用进任何系统目录**。日常操作就是开始菜单点图标。
3. 你的**单词本 / 日志 / AI 配置**落在 `%LOCALAPPDATA%` 下面（§7.2），**卸载会跟着一起删**，重要的单词本先导出。

---

## 1. 先弄懂三个词：路径、命令、证书

### 1.1 "路径"是什么

路径 = 从哪块盘开始、一层一层走进去、最后到哪个文件。跟说快递地址一个道理：`中国 → 北京 → 海淀区 → XX 路 3 号`。

`D:\RAG\EtymologyRAG_11.101.0.0_x64-withdata.msix` 一段一段读：

| 这一段 | 叫什么 | 意思 |
|---|---|---|
| `D:` | 盘符 | 你的 D 盘（第二块硬盘 / 第二个分区） |
| `\` | 分隔符 | 往里走一层 |
| `RAG` | 文件夹名 | D 盘里一个叫 RAG 的文件夹 |
| `\EtymologyRAG_11.101.0.0_x64-withdata.msix` | 文件名 | 安装包本身。最后那段 `.msix` 是**扩展名**，表示"这是一个应用安装包" |

三种"位置"最容易混，一次分清：

| 说法 | 例子 | 指什么 | 你能改吗 |
|---|---|---|---|
| **安装包在哪** | `D:\RAG\...msix` | 你要双击的那个文件的位置 | 能（放哪都行） |
| **装到哪去了** | `C:\Program Files\WindowsApps\...` | Windows 装进去的位置 | **不能**，系统定的 |
| **你的数据在哪** | `%LOCALAPPDATA%\...` | 单词本、日志、AI 配置 | 不能，但能整个拷走 |

**怎么拿到一个文件的准确路径**（不用手打，也就不会打错）：

- 打开那个文件夹 → **点一下窗口顶部的地址栏** → 路径变成可复制的文字 → `Ctrl+C`；
- 或者 **Shift + 右键点那个文件** → 菜单里 **「复制为路径」** → 得到带引号的完整路径。

### 1.2 "命令行 / 终端"是什么

就是一个**靠打字让电脑干活**的窗口，没有按钮。打开后你会看到这么一行：

```
PS C:\WINDOWS\system32>
```

- `PS` = 你在 PowerShell 里（另一种老的叫 `cmd`，长得像 `C:\>`，**本文一律不用它**）；
- `C:\WINDOWS\system32` = **你当前"站"在哪个文件夹**，它是会变的；
- `>` 后面是光标，在那儿打字，**按回车**才执行。

**为什么装这个包会用到它？** 只用一种情况：**要给的命令只有两句**，比点六屏向导更快、更不会点错。想完全不碰它也行——§4 是全程点鼠标，§5 是两句命令，两条路效果完全一样。

### 1.3 "证书"是什么，为什么会出现"未受信任"

MSIX 包上有一道**签名**，用来回答 Windows 的两个问题："这包是谁做的？做完之后有没有被人改过？"

签名要用一张证书。证书分两种：

| | 正式证书（商店版 / 花钱买的） | 现在这个包用的**自签证书** |
|---|---|---|
| 谁签的 | 权威机构；商店版由**微软**替我们重签 | 我们自己用 Windows 自带工具造的 |
| Windows 认识它吗 | **天生认识** | **不认识**，要你先手动说一句"这张可信" |
| 用户要做什么 | 双击就能装 | **先信任一次证书**，再装 |
| 在哪 | —— | §4 的六屏向导 / §5 的一句命令 |

所以这套流程里多出来的那一步，**不是程序有问题，是"还没买证书、还没上商店"的临时状态**。§10 讲以后从商店装会简化成什么样。

本机实测的现状：这个包的签名状态是"**签名完整，只差根证书没被信任**"——缺的就是"信任"这一下。

---

## 2. 装之前，先看清你手上有什么

打开 `D:\RAG`，点窗口上方 **「查看」→ 勾选「文件扩展名」**，让文件名后面的 `.msix` / `.cer` 显示出来，然后对照下面两种。

### 情况 A：文件夹里只有 1 个文件

```
D:\RAG\
└── EtymologyRAG_11.101.0.0_x64-withdata.msix      ← 892 MiB
```

说明它有正式签名（商店下载的，或以后用买来的证书签的）。**直接看 §3，双击就行。**

### 情况 B：文件夹里有 2 个文件

```
D:\RAG\
├── EtymologyRAG_11.101.0.0_x64-withdata.msix      ← 892 MiB，程序 + 词库
└── EtymologyRAG-dev.cer                          ← 不到 1 KB，证书
```

这是**自签包**，也就是现在这一版。先信任证书（§4 点鼠标 / §5 两句命令），再装。

⚠️ **两个文件必须是一起拿到的一对。** 用了别人的 `.cer`，装的时候会报 `0x800B0109`，而且错误信息里看不出原因（§9 第一行、§12 第 1 条）。

### 顺手确认你没拿错包

| 文件名里带这些字样 | 大小 | 是什么 | 该装吗 |
|---|---|---|---|
| `_x64-withdata.msix` | **892 MiB** | 程序 + 9 个词库，开箱即用 | ✅ **装这个** |
| `_x64.msix` | 18.7 MiB | 只有程序，词库要另装 | ❌ 装完会提示"词库未安装" |
| `-unsigned.msix` | 17 MiB | 未签名，Windows 会拒装 | ❌ 别碰 |
| `EtymologyRAG-Data-2026.11.exe` | 833 MiB | 词库包，给 exe 版用的 | ❌ 装 MSIX 不需要它 |

看不准大小：**右键那个文件 → 属性 → 「大小」**（Windows 显示的是 MiB，所以 892 MiB 会显示成"891 MB"，是同一个东西）。

---

## 3. 路线甲：双击，一路点下去（情况 A 专用）

1. **双击**那个 `.msix`。
2. Windows 弹出 **「应用安装程序」** 窗口（本机已确认装了它，版本 1.29）。窗口里会写：应用名称 `EtymologyRAG`、发行者 `EtymologyRAG contributors`、版本 `11.101.0.0`。
3. 点蓝色 **「安装」**。
4. 等它转圈。892 MiB 要解开成 4.57 GiB，**几分钟都正常**，别关窗口。
5. 出现 **「此产品已安装」** 和蓝色 **「打开」** → 点「打开」→ 浏览器自动打开查词页面。

完事，一个字都不用打。

> 如果第 2 步什么都没弹，或者弹的是「此应用包未受信任」——那说明手上这个是情况 B 的自签包，去 §4。

---

## 4. 路线乙：双击信任证书 + 双击安装（情况 B，全程鼠标）

### 4.1 第一步：打开证书文件

**双击** `D:\RAG\EtymologyRAG-dev.cer`。

- 如果先弹一个 **「打开文件 - 安全警告」**（文件是从网上下的 / U 盘来的会有），点 **「打开」**；
- 接着出现一个标题叫 **「证书」** 的小窗口，里面写着 `颁发给: EtymologyRAG contributors`、`颁发者: EtymologyRAG contributors`。
  两行一模一样是**正常**的——自己给自己签的证书就是这样。

### 4.2 第二步：点「安装证书…」，走六屏向导

在「证书」窗口的下方点 **「安装证书…」** → 弹出 **「证书导入向导」**。

六屏里只认两个关键词：**本地计算机**、**受信任人**。

| 第几屏 | 屏幕上写什么 | 你怎么点 |
|---|---|---|
| ① 欢迎 | 「欢迎使用证书导入向导」，底部有「存储位置」两行单选 | 选 **「本地计算机」**（**不要**选"当前用户"）→ **「下一步」** |
| — | **「你要允许此应用对你的设备进行更改吗？」**（蓝底系统弹窗） | 点 **「是」**。这一步要管理员账号，没有就过不去 |
| ② 要导入的文件 | 文件名已经填好 | 直接 **「下一步」** |
| ③ 证书存储 | 「自动选择证书存储」/「将所有证书都放入下列存储」 | 选 **「将所有证书都放入下列存储」** → 点 **「浏览…」** |
| ④ 选择证书存储 | 一长串文件夹名字 | 找到并选中 **「受信任人」**（英文 Trusted People）→ **「确定」** |
| ⑤ 正在完成… | 最后确认 | **「完成」** |
| — | 「导入成功」 | 「确定」，然后把窗口都关掉 |

**为什么必须选"本地计算机"**：MSIX 判断"这个包受不受信任"是**整台机器**一起判的。放进"当前用户"的柜子，装的那一刻照样报未受信任——这是最常见的白走一趟。

**为什么是"受信任人"而不是"受信任的根证书颁发机构"**：旁加载自签应用，微软指定的位置就是「受信任人」。「根」那个柜子是给权威机构根证书用的，不该塞自签证书。

> 不同 Windows 版本的向导文字会略有差别。抓住两处就够：**①本地计算机 ②受信任人**。看到"密码"这一屏，说明你选的不是 `.cer` 而是 `.pfx` 之类的另一种文件——本流程没有这种文件。

### 4.3 第三步：装

回到 `D:\RAG`，**双击** `.msix` → 「应用安装程序」窗口 → **「安装」** → 等 → **「打开」**。

跟 §3 完全一样。证书那一关已经过了，这次不会再说不受信任。

### 4.4 如果双击没反应

有些被精简/清理过的系统把 `.msix` 的"双击打开"关联删掉了（本机这个关联是**每个用户单独记**的，清理软件会动它）。表现：双击一下，什么也没发生。

先试右键：**右键 `.msix` → 有没有「安装」**。有就点它。没有就走 §5 的两句命令——比去找关联恢复快得多。

---

## 5. 路线丙：只有两句命令（会打字的话，这条最稳）

### 5.1 为什么推荐这条

- 只有**两句**，能复制粘贴，不会在"选择证书存储"那一屏选错柜子；
- 两句都写**完整路径**（`D:\` 开头），所以**不需要先切换目录**。
  这一点特别说明：网上大量教程的第一步是 `cd 某个目录`，而你不知道自己"站"在哪，就会一直报"找不到路径"。**这里没有 `cd`。**

### 5.2 打开一个管理员窗口

| 系统 | 怎么点 |
|---|---|
| Win11 / Win10 通用 | 按 **`Win + X`** → 点 **「终端(管理员)」**（较老的 Win10 叫 **「Windows PowerShell(管理员)」**）→ 弹窗点 **「是」** |
| 备用 | 开始菜单 → 直接敲 `powershell` → 在「Windows PowerShell」上**右键** → **「以管理员身份运行」** |

**确认自己真的是管理员**：标题栏带「管理员」三个字就够了。要硬证据就敲这行：

```powershell
whoami /groups | findstr S-1-16-12288
```

有输出 = 是管理员；一行都没有 = 不是，重开一个窗口。

> ⚠️ 别用黑底的 `cmd`（提示符是 `C:\>`）。`Import-Certificate`、`Add-AppxPackage` 都是 PowerShell 专有命令，`cmd` 一个都不认识，只会回你「不是内部或外部命令」。

### 5.3 第一句：把证书放进"受信任人"

```powershell
Import-Certificate -FilePath "D:\RAG\EtymologyRAG-dev.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople
```

一个字一个字拆：

| 这一段 | 是什么 | 少了它会怎样 |
|---|---|---|
| `Import-Certificate` | **导入证书**这个动作 | —— |
| `-FilePath` | 参数名：要导入哪个文件 | 它不知道拿哪个 |
| `"D:\RAG\EtymologyRAG-dev.cer"` | **证书文件的完整路径**（就是 §1.1 那种写法，只是把文件名换成 `.cer`） | 报「找不到路径」——九成是盘符或文件夹名打错 |
| `-CertStoreLocation` | 参数名：放进哪个柜子 | —— |
| `Cert:\LocalMachine\TrustedPeople` | 柜子的地址。`Cert:` 是**证书库的"盘符"**（证书库也是一块可以浏览的盘，跟 `C:` 一个道理）；`LocalMachine` = **这台机器的**（不是某个用户的）；`TrustedPeople` = **受信任人** | 放错柜子 = 等于没放，装的时候照样报未受信任 |

**不会打路径怎么办**（零基础最稳的办法）：把这句打到 `-FilePath "` 就停下，然后**从资源管理器把那个 `.cer` 拖进这个窗口**——路径会自动补全、还带引号。一个字母都不会错。

回车后正常回给你一小段摘要：

```
Thumbprint                                Subject
----------                                -------
C297929C6A6737454867DF53889308D18CA2D3B0  CN=EtymologyRAG contributors
```

看到 `CN=EtymologyRAG contributors` 就算成了。

### 5.4 第二句：装

```powershell
Add-AppxPackage -Path "D:\RAG\EtymologyRAG_11.101.0.0_x64-withdata.msix"
```

| 这一段 | 是什么 |
|---|---|
| `Add-AppxPackage` | **安装一个应用包**（Windows 自带命令，跟我们程序无关） |
| `-Path` | 参数名：要装哪个文件 |
| `"D:\RAG\EtymologyRAG_11.101.0.0_x64-withdata.msix"` | **安装包的完整路径**。养成加引号的习惯——路径里万一有空格（`D:\我的 项目\`）也不会断成两截 |

回车后：**没有进度条，光标就停在那儿**，这是正常的。它背后在干四件事：校验签名 → 解包 → 把 4.57 GiB 写进 `C:\Program Files\WindowsApps\...` → 注册开始菜单图标。

**892 MiB 的包，等 1～5 分钟都正常**，期间别关窗口、别重复按回车。

**成功的样子**：光标回到下一行等你输入，**没有任何红字**。PowerShell 的规矩是"没消息就是好消息"。

这两句**不需要** `-Force`，也**不要**加 `-AllowUnsigned`（那是未签名包用的，加了等于绕过签名检查）。

### 5.5 顺手确认一句

```powershell
Get-AppxPackage EtymologyRAG.Desktop | Select-Object Name, Version, InstallLocation
```

| 这一段 | 是什么 |
|---|---|
| `Get-AppxPackage EtymologyRAG.Desktop` | 从"已安装的应用"清单里挑出这个包。`EtymologyRAG.Desktop` 是**包名**（内部名字，不是开始菜单上显示的 `EtymologyRAG`）。少写 `.Desktop` 就查不到，会误以为没装上 |
| `\|` | 竖线，把左边的**结果**交给右边处理 |
| `Select-Object Name, Version, InstallLocation` | 只显示这三列，其它噪音砍掉 |

期望看到：

```
Name                  Version    InstallLocation
----                  -------    ---------------
EtymologyRAG.Desktop  11.101.0.0  C:\Program Files\WindowsApps\EtymologyRAG.Desktop_11.101.0.0_x64__xxxxxxxx
```

`InstallLocation` 末尾那串字母是由发布者名字算出来的，每台机器都一样，不用管。

---

## 6. 装完怎么用

### 6.1 三种启动方式，效果一样

1. **开始菜单**：按 `Win` 键 → 敲 `EtymologyRAG` → 点图标（最省事）。
2. **任意窗口里敲名字**：

   ```powershell
   EtymologyRAG.exe
   ```

   为什么敲个名字就能跑：装包时清单里注册了"命令别名"，系统在
   `%LOCALAPPDATA%\Microsoft\WindowsApps\` 放了一个 0 字节的"门牌"，那个目录本来就在系统的搜索路径里。

   > 别用 `where EtymologyRAG.exe` 查——在 PowerShell 里 `where` 是另一个命令的别名，会报「缺少参数」。
   > 要查就写 `Get-Command EtymologyRAG.exe`。

3. **固定到任务栏**：开始菜单里右键图标 → 「固定到任务栏」。

### 6.2 启动后会发生什么

**默认浏览器自动打开** `http://127.0.0.1:5099/`（5099 被别的程序占了就依次试 5100、5101…）。

浏览器没自动开？自己开浏览器，地址栏输入 `http://127.0.0.1:5099/` 回车，一样能用。
已经开着一份时再点图标**不会起第二份**，而是把浏览器送到正跑着的那一份。

想自己控制：`EtymologyRAG.exe --port 5200`（换端口）、`EtymologyRAG.exe --no-browser`（不自动开浏览器）。

---

## 7. 三个位置：程序、词库、你的数据

### 7.1 程序与词库：`C:\Program Files\WindowsApps\...`（系统管的，**别进去**）

```
C:\Program Files\WindowsApps\EtymologyRAG.Desktop_11.101.0.0_x64__<一串字母>\
├── AppxManifest.xml        ← 给 Windows 看的"身份证"
├── AppxSignature.p7x       ← 签名（用 §4/§5 信任的那张证书签的）
├── Assets\                 ← 开始菜单里那个图标
└── EtymologyRAG\           ← 你要用的东西全在这一层
    ├── EtymologyRAG.exe    ← 主程序（开始菜单点开的就是它）
    ├── _internal\          ← Python 运行时 + 网页界面（114 个文件）
    └── data\               ← 9 个词库（只有 -withdata 的包才有）
        ├── DATA_VERSION.json          ← 词库清单：版本、字节数、校验值
        ├── unified_db\vocabulary.db   ← 主库 4.23 GiB，238 万词条
        ├── ecdict.db  oewn.db  cmudict.db  collocations.db
        ├── degree_scale.db  polarity.db  word_family.db  wordfreq.db
        └── ...
```

**双击 `C:\Program Files\WindowsApps` 会弹「你当前无权访问该文件夹」——这不是装失败。**
那个目录归系统管、只读，是为了防止程序被随手改掉（改了就签名失效）。你不需要进去，也不需要改权限。

真要只看一眼（只读，不改任何东西）：

```powershell
Get-ChildItem "$((Get-AppxPackage EtymologyRAG.Desktop).InstallLocation)\EtymologyRAG"
```

| 这一段 | 是什么 |
|---|---|
| `( ... )` | 先把括号里跑完，得到一个"包对象" |
| `.InstallLocation` | 取它的安装位置（就是上面那串完整路径） |
| 后面接 `\EtymologyRAG` | 再往下走一层，到主程序那一层 |

应该看到三样：`EtymologyRAG.exe`、`_internal`、`data`。

### 7.2 你的数据：`%LOCALAPPDATA%` 下面

单词本、日志、AI 配置（`ai.json`）都在这里。**MSIX 打包的程序写文件时，系统会把落点换成包自己的目录**（这叫"写入重定向"，是 MSIX 的标准行为）：

```
程序以为它在写：  %LOCALAPPDATA%\EtymologyRAG\logs\console.log
                            │  系统替换写入位置
                            ▼
实际落在：        %LOCALAPPDATA%\Packages\EtymologyRAG.Desktop_<一串字母>\
                    └── LocalCache\Local\EtymologyRAG\logs\console.log
```

程序自己感觉不到差别，功能不受影响。**代价是**：MSIX 版和你以前用 exe 版装的，单词本不互通。

**用资源管理器看它（不用命令行）**：地址栏输入 `%LOCALAPPDATA%` 回车 → 进 `Packages` → 进 `EtymologyRAG.Desktop_...` → `LocalCache` → `Local` → `EtymologyRAG`。

> `%LOCALAPPDATA%` 是个"代字号"，不是真叫这个名字的文件夹。实际是 `C:\Users\<你的用户名>\AppData\Local`。
> 为什么不用 `%APPDATA%`：那个是"漫游"目录，公司域账户会把它同步到服务器，几个 GB 的东西不该跟着同步。

### 7.3 让程序自己汇报位置

```powershell
EtymologyRAG.exe --selftest
```

⚠️ 这是**没有黑窗口的 GUI 版**，它打印的内容**不会出现在你敲命令的这个窗口里**，而是写进日志文件。
所以顺序是：先按 §7.2 找到 `console.log` → 用记事本打开 → 看最后 40 行。里面这四行是验收标准：

```
data_source        found
data_candidates    <程序目录>\data | ...        ← 第一项必须是程序目录
data_integrity     ok(9/9, 4.57 GB, data=2026.11)
DATA_DIR_OK        OK
```

> §7.2 这条"重定向"目前**还没在真机上装过验证**（本机没有管理员权限、也没开开发人员模式）。
> 你装完如果发现落点跟这里写的不一样，告诉我，我改成实测结论。

---

## 8. 卸载 / 撤销信任 / 残留

### 8.1 卸载（图形界面最省事）

**设置 → 应用 → 应用和功能**（Win11：设置 → 应用 → 已安装的应用）→ 找到 `EtymologyRAG` → 点它 / 点右侧「…」→ **「卸载」**。

或者一句命令：

```powershell
Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage
```

`-withdata` 卸载后**那 4.57 GiB 跟着一起消失**——这是"词库进包"换来的实际好处
（旧的"程序进包、词库另装"装法，卸载会在用户目录里剩 4.57 GiB）。

⚠️ **§7.2 那个 `LocalCache` 也会一起删**，里面是你的单词本。
**卸载前先导出**：右栏「单词本」→ 导出；或者把 `vocab_user.db` 整个拷到别处。

### 8.2 撤销信任（平时不用管）

```powershell
Get-ChildItem Cert:\LocalMachine\TrustedPeople | Where-Object Subject -like '*EtymologyRAG*' | Remove-Item
```

撤销后**已装好的程序照常能跑**，只是下次再装/升级之前要重新信任一次。所以别没事去删它。

### 8.3 可能剩下的东西

| 残留 | 什么时候留下 | 怎么清 |
|---|---|---|
| `%LOCALAPPDATA%\EtymologyRAG\`（可能含 4.57 GiB 词库） | 装过 18.7 MiB 那个包，或装过 exe 版 | 确认没有程序在跑，手动删 |
| `%LOCALAPPDATA%\Programs\EtymologyRAG\` | 装过 Inno 的那两个 exe | 控制面板 → 卸载程序 |
| `D:\RAG` 里的安装包和 `.cer` | —— | 装完可以删，也可以留着备查 |

---

## 9. 出了问题：按你会看到的原话查

| 你会看到的 | 原因 | 怎么办 |
|---|---|---|
| 「此应用包未受信任」/ 错误码 `0x800B0109` | 证书没进"受信任人"；或进了"当前用户"的柜子；或信任的是**另一张同名证书** | 重做 §4 或 §5.3。还不行就用 §5.3 那句命令（它一定落在机器级柜子），别用向导 |
| 双击 `.msix` 什么都没发生 | 这台机器的 `.msix` 关联被精简了（每个用户单独记，清理软件会动） | 走 §5 的两句命令；或右键看有没有「安装」 |
| 「无法打开此应用包」/ `0x80073CF3` | 包与系统架构不符（32 位系统装 x64 包） | 确认是 64 位 Windows |
| 提示要在「开发者选项」里启用**旁加载**或**开发人员模式** | 系统把旁加载关了 | Win10：设置 → 更新和安全 → 开发者选项；Win11：设置 → 系统 → 开发者选项 → 选「旁加载应用」（或「开发人员模式」）→ 再装一次 |
| 「此产品已安装」 | 已经装过了 | 想重装先卸载（§8.1） |
| 装完启动提示「词库未安装」 | 装的是 18.7 MiB 那个 `_x64.msix` | 卸载后改装 892 MiB 的 `-withdata` |
| 装到一半说磁盘空间不足 | C 盘不够 | 需要 **≥ 6 GiB** 空闲（最终 4.57 GiB + 安装临时空间）。**腾不出来就换 exe 路线装到 D 盘**（§0 第 1 条） |
| 点图标没反应 / 浏览器没开 | 端口被占，或拉起浏览器失败 | 手动开浏览器访问 `http://127.0.0.1:5099/`；不行就 `EtymologyRAG.exe --port 5200` |
| 弹「启动超时」，但浏览器里其实能用 | 已知瑕疵：拉起浏览器失败会被重试到 25 秒才报超时，服务其实早起来了 | 忽略它，浏览器能用就行。下一版修 |
| 「无法加载文件 …install_dev.ps1，因为在此系统上禁止运行脚本」 | 你在跑仓库里那个打包机脚本，跟安装无关 | 你不用那个脚本，用 §5 的两句命令 |

---

## 10. 以后从商店装，会简单成什么样

你说得对：**上了微软商店之后，用户点一下、什么都不用管**。原因不是"商店发证书给我们"，而是
**商店用微软自己的证书替我们重签这个包**——而微软的根证书是每台 Windows 天生就信任的。

| | 现在（自签证书） | 商店版 |
|---|---|---|
| 用户拿到什么 | 一个 `.msix` + 一个 `.cer` | 商店页面上的「获取」按钮 |
| 要信任证书吗 | **要**（§4 六屏 / §5 一句） | **不要** |
| 要碰命令行吗 | 图形界面路线可以完全不碰 | 完全不碰 |
| 谁签名 | 我们的自签证书（Windows 不认识） | 微软（Windows 天生认识） |
| 下载多大 | 892 MiB | 一样 892 MiB（词库在包里） |
| 更新 | 手动下新包 | 商店自动更新 |
| SmartScreen 警告 | 有 | 没有 |

所以 §4 和 §5 这两条路，是**"还没上商店、也还没买代码签名证书"期间的一次性麻烦**，不是产品的最终形态。

⚠️ 一句实话：**买代码签名证书也不等于有商店那种体验**。2024 年起 OV/EV 证书都不再有"装上就立刻放行"的待遇，
SmartScreen 看的是"这个发布者被多少人装过"（声誉）。商店那层信任是微软自己给的，买不到。

---

## 11. 一页速查卡

```
① 看清手上有什么
   D:\RAG\ 里是 .msix + .cer  → 自签包，先信任证书
   D:\RAG\ 里只有 .msix       → 双击直接装
   认准 892 MiB 的 -withdata

② 图形界面路线（不碰命令行）
   双击 .cer →「安装证书…」→ 本地计算机 → UAC 点「是」
            → 将所有证书都放入下列存储 → 浏览 → 受信任人 → 完成
   双击 .msix →「安装」→ 等 →「打开」

③ 命令行路线（两句，不用 cd）
   Win+X → 终端(管理员)
   Import-Certificate -FilePath "D:\RAG\EtymologyRAG-dev.cer" -CertStoreLocation Cert:\LocalMachine\TrustedPeople
   Add-AppxPackage -Path "D:\RAG\EtymologyRAG_11.101.0.0_x64-withdata.msix"

④ 确认
   Get-AppxPackage EtymologyRAG.Desktop | Select-Object Name, Version, InstallLocation

⑤ 启动
   开始菜单搜 EtymologyRAG

⑥ 卸载（卸载前先导出单词本）
   设置 → 应用 → 应用和功能 → EtymologyRAG → 卸载
```

---

## 12. 给"要准备这个文件夹的人"（打包 / 发货方）

一个能直接发给别人的文件夹应该长这样（两个文件**必须配套**）：

```
D:\RAG\
├── EtymologyRAG_11.101.0.0_x64-withdata.msix     934,737,101 B，sha256 9b165c6c…
└── EtymologyRAG-dev.cer                         920 B，指纹 C297929C…
```

- `.msix` 取自 `build\windows\_out\msix\`（带 `-withdata` 的那个）；
- `.cer` 现在由 `make_msix.py` **自动复制一份**到同一个产物目录，源头是
  `build\windows\_work\msix\devcert\EtymologyRAG-dev.cer`。**只发公钥，私钥永远不出这台机器的用户证书库。**

配套性怎么验（两行的输出必须**完全一样**）：

```powershell
(Get-AuthenticodeSignature "D:\RAG\EtymologyRAG_11.101.0.0_x64-withdata.msix").SignerCertificate.Thumbprint
(New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 "D:\RAG\EtymologyRAG-dev.cer").Thumbprint
```

本机两个都是 `C297929C6A6737454867DF53889308D18CA2D3B0`。不一样 = 发错证书，
用户装不上、还看不出原因。

⚠️ 三个坑（都踩过）：

1. **本机上存在两张同名证书**：`CN=EtymologyRAG contributors`，指纹分别是 `C297929C…` 与 `9DB597CA…`。
   信任了错的那张，装的时候报 `0x800B0109`，而错误信息里"证书"两个字看着都对——极难定位。
   所以发出去的 `.cer` 必须取**打这个包那次**导出的那张（`make_msix.py` 每次都会重导正确的那张）。
2. **自签证书 2027-10-21 到期**。到期后新机器装不上（时间戳只对正式证书有意义）。
   要长期给人用 → 走商店（§10）或买正式证书。
3. **`install_dev.ps1` 只给打包机用**，它内部用 `$PSScriptRoot` 往上三层算仓库根，
   拷到 `D:\RAG` 单独跑会直接抛错。别把它当安装器发出去——用户只需要 §5 那两句。

---

## 13. 这些路径在代码里对应哪一行（给维护者）

| 文档里的路径 | 谁决定的 | 代码位置 |
|---|---|---|
| 包名 `EtymologyRAG.Desktop`、发布者 | `identity.json`（唯一来源） | `build/windows/msix/identity.json` |
| 包内 `EtymologyRAG\` 这一层 | 清单里 `Executable="EtymologyRAG\EtymologyRAG.exe"` | `build/windows/msix/AppxManifest.xml.in` |
| 包内 `<exe 同层>\data\` | `stage()` 里的 `app_prefix + DATA_HEAD` | `build/windows/make_msix.py` `stage()` |
| `_out\msix\EtymologyRAG-dev.cer` | 签名成功后顺手复制公钥 | `build/windows/make_msix.py` `main()` 尾部 |
| 词库落点（候选 0/1/2） | `data_candidates()` | `web_service/launcher.py` |
| 用户数据（日志 / 单词本 / ai.json） | `user_dir()` / `log_dir()` / `user_db()` | `web_service/paths.py` |
| 只监听 `127.0.0.1` | Flask 启动参数 | `web_service/web_api.py` |
| 「启动超时」那条已知瑕疵 | `open_browser_when_ready()` | `web_service/launcher.py` |
