# MSIX 打包（V11.85 起；当前产物 11.90）

> 一句话：**程序进 MSIX，词库不进。** 一条命令出包。侧载分发签名是必需的（Publisher 必须等于证书 Subject）；**走商店发行则不需要我们自己的证书**（§9）。

## 0. 为什么是 MSIX

| 目的 | MSIX 给的东西 | Inno 安装包给不了的 |
|---|---|---|
| 防「改个名字就当成自己的」 | 包**必须签名**，Publisher 与证书绑定；篡改一个字节签名就失效 | exe 谁都能重打包 |
| 干净卸载 | `Remove-AppxPackage` 连注册表/文件/开始菜单一起收 | 卸载残留要靠自己写 `[UninstallDelete]` |
| 升级可管理 | 包身份 + 版本号单调递增，系统认「这是同一个应用的下一版」 | 只能靠 AppId 猜 |
| 商店上架 | `.msix` / `.msixbundle` / `.msixupload` 都收（推荐 `.msixupload`，带符号文件便于崩溃分析） | 见 §9：不需要自己的证书，但**身份**与**词库**要另做 |

代价（必须知道）：

· **MSIX 必须签名才能装**，连旁加载也一样。自签证书要先把公钥装进「受信任人」（管理员一次）。
· 安装目录 `C:\Program Files\WindowsApps` **只读**，程序不能往里写任何东西
  —— 这一条直接决定了词库放哪（见 §5）。
· 4.5 GB 主库**不能**打进包：每次升级都要重写一遍，用户还没法自己换库。

## 1. 什么进包、什么不进

```
包内（staging）
  AppxManifest.xml
  Assets\Square44x44Logo.png / Square150x150Logo.png / StoreLogo.png
  EtymologyRAG\EtymologyRAG.exe + _internal\…      ← PyInstaller 的全部产物
  LICENSE.txt                                      ← AGPL-3.0 分发二进制必须带
```

**不进包**：`data\`（词库）、`vocab_user.db`、`translation_tm.db`、`dbkey.hex`。
`make_msix.py` 的 `precheck()` 里有一条硬闸：staging 里出现这些名字就**拒绝打包**，
不是「提醒一下」。理由：词库进了包，`data_root()` 就指向 WindowsApps 里的只读副本，
换库要重打整个包，而且这些库本来就是「用户可写数据」。

> 关于体积上限的两条事实（`learn.microsoft.com` 官方页）：
> **整包 25 GB**（`.msix` / `.msixbundle` 都是），**单文件 4 GiB** 那条限制
> 只针对 **PE 文件签名**（exe/sys），不是 MSIX 内容限制。
> 所以 4.5 GB 的词库**能**进包（2026-10-21 已实测：单个 **4.234 GiB** 的文件
> `makeappx` 10.0.26100 直接收下，没有 4 GiB 墙，见 §9.6）—— 我们选择不进，
> 理由如上，**不是**被限制卡住。

## 2. 一条命令

```bat
:: 1) 先有 PyInstaller 产物（build\windows\_out\EtymologyRAG\EtymologyRAG.exe）
venv\Scripts\python.exe -m PyInstaller --noconfirm ^
    --distpath build\windows\_out --workpath build\windows\_work ^
    build\windows\etymology_rag.spec

:: 2) 打包 + 自签名（本机验证）
venv\Scripts\python.exe build\windows\make_msix.py --dev-cert

:: 3) 正式分发（¥600 代码签名证书）
venv\Scripts\python.exe build\windows\make_msix.py ^
    --pfx D:\cert.pfx --pfx-password *** --timestamp http://timestamp.digicert.com
```

产物：

```
build\windows\_out\msix\EtymologyRAG_11.87.0.0_x64.msix            ← 已签名
build\windows\_out\msix\EtymologyRAG_11.87.0.0_x64-unsigned.msix   ← 未签名（名字就写了 -unsigned）
build\windows\_work\msix\stage\                                    ← staging（下次覆盖）
build\windows\_work\msix\devcert\EtymologyRAG-dev.cer              ← 自签公钥（装信用）
```

**未签名的包文件名带 `-unsigned`**：不是美化，是防止有人把「试出来的包」当成分发件发出去。
`install_dev.ps1` 挑包时也会跳过 `-unsigned`。

## 3. 签名：三选一，必须显式

| 参数 | 用途 | 装到别人机器上 |
|---|---|---|
| `--dev-cert` | 本机验证。首次自动用 `certreq` 签一张自签证书（当前用户「个人」库，1 年有效） | ❌ 对方看到「未知发布者」，必须信任证书才能装 |
| `--pfx X.pfx --pfx-password …` | 正式分发 | ✅ 根由 CA 预置，双击即可安装 |
| `--no-sign` | 只想看包长什么样 | ❌ 装不上（`0x800B0100`） |

**Publisher 必须与证书 Subject 逐字符相同。** 这一条不是我们加的规矩，是 Windows 的：
不一致时 `signtool sign` 会失败（AppxPackaging 报 `0x8007000B`，事件 150）。

所以换证书时**只改一处**：`build/windows/msix/identity.json` 的 `publisher`。

```jsonc
"publisher": "CN=EtymologyRAG contributors"   // ← 换成你证书的真实 Subject
```

怎么查证书 Subject（不用 PowerShell）：

```bat
certutil -dump D:\cert.pfx -p 密码 | findstr /i "Subject"
```

> 实测：自签证书 `CN=EtymologyRAG contributors` 签 `EtymologyRAG_11.87.0.0_x64.msix`
> → `Successfully signed`。**这一步成功就等于证明了清单的 Publisher 与证书 Subject 一致**
> —— 不一致的话 signtool 根本不会给你这个「成功」。

## 4. 安装 / 卸载

```powershell
# 以管理员身份运行（写机器级证书库必须）
powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1

# 卸载
Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage

# 撤销信任（不想留着那张自签证书时）
Get-ChildItem Cert:\LocalMachine\TrustedPeople |
    Where-Object Subject -like '*EtymologyRAG*' | Remove-Item
```

`install_dev.ps1` 只做两件事：`Import-Certificate … Cert:\LocalMachine\TrustedPeople`
和 `Add-AppxPackage -Path …`。

不想装证书也可以：**打开「开发人员模式」**（设置 → 隐私和安全性 → 开发者选项），
然后 `Add-AppxPackage -AllowUnsigned -Path …-unsigned.msix`。
开发人员模式是机器级开关，同样需要管理员。

正式证书签的包**不需要**这个脚本：双击 `.msix` 就行。

## 5. 词库放哪（MSIX 下最重要的一条）

MSIX 装到 `C:\Program Files\WindowsApps\…`（只读），`resource_root()/data` 里没有词库。
`launcher.py` 从 V11.85 起按**候选**逐个探测，谁有主库就接谁：

| 顺序 | 位置 | 谁在用 |
|---|---|---|
| 1 | `<exe 目录>\data` | 便携版 / 手动把库放在 exe 旁边的 Inno 版 |
| 2 | `%LOCALAPPDATA%\EtymologyRAG\data` | **词库包固定装到这里 —— MSIX 版与 Inno 版都靠它** |
| 3 | `%LOCALAPPDATA%\Programs\EtymologyRAG\data` | 老路径（V11.85 之前词库包的落点），留着只为了不让老装机变砖 |

`--data-dir` 与 `ETYMOLOGY_DATA_DIR` 仍然优先于这三条（显式指定永不探测）。

一个都没有时：MSIX 装法把默认值给**用户目录**（`%LOCALAPPDATA%\EtymologyRAG\data`），
并把三个候选一起写进弹窗 —— 不能把人指向 `WindowsApps`，那地方塞不进去。

**词库怎么装**：直接跑 `EtymologyRAG-Data-*.exe`，**不用改任何路径**。
词库包从 V11.85 起把 `{app}` 固定在 `%LOCALAPPDATA%\EtymologyRAG`，也就是上面第 2 条；
它也不再有「先装程序」的前置检查（那项检查查的是 Inno 的 `InstallLocation`，
MSIX 版不写这个键，等于把 MSIX 用户全挡在门外）。所以「先装词库、后装程序」也成立。

## 6. 实测数字（2026-10-21，本机）

| 项 | 值 |
|---|---|
| Windows | 10.0.19045.6466（22H2），**当前会话非管理员**，开发人员模式**关** |
| SDK | `KitsRoot10 = F:\`，makeappx / signtool 是 **10.0.26100.9457**（装在 F 盘，不在默认的 `C:\Program Files (x86)\Windows Kits\10`） |
| staging | **27.9 MB / 118 个文件**，最大 `EtymologyRAG.exe` 7.6 MB |
| 包 | **16.3 MB**（`makeappx` 会压缩） |
| 打包耗时 | **≈18 s**（含复制、打包、回读校验 118 个文件） |
| 图标资产 | 44×44 **6,054 B** / 150×150 **58,096 B** / 50×50 **7,692 B** |
| 自签证书 | `CN=EtymologyRAG contributors`，SHA1 `C297929C6A6737454867DF53889308D18CA2D3B0`，有效期 1 年 |
| 签名 | `Successfully signed`；`signtool verify /pa` = **签名完整，根证书未受信**（自签必然） |

## 7. 没验证的事（诚实清单）

本机**没有管理员权限、开发人员模式是关的**，所以下面三件只能等有权限的机器做：

1. **真正装一次**（`install_dev.ps1`）→ 开始菜单出现图标、点开能起服务、`EtymologyRAG.exe --selftest` 能跑。
   装完最该看的是 V11.86 新增的那四行：
   `data_version`（`2026.11`）/ `data_integrity`（应为 `ok(9/9, 4.57 GB, data=2026.11)`）/
   `data_db_present`（`9/9`）/ `data_total_bytes`（`4893900800`）。
   词库没装全时 `data_integrity` 会写 `truncated N: …` 或 `missing N: …`，
   **退出码 6**（`4` 是「根本没装」，两者别混）。
2. **词库落点**：MSIX 装法下 `%LOCALAPPDATA%` 是否被重定向
   （理论上 FullTrust 进程不做文件系统虚拟化，但这条要实测确认）。
3. **升级**：装 11.86 再装 11.87（两个包现在都在 `_out\msix\`），
   确认 `AppxManifest` 的版本单调递增能被识别成升级，而不是并存两个。

已经验证到的是：包的结构、清单语义（`makeappx` 会做**完整**的清单校验）、
119 个文件的字节与 staging 一致、块映射覆盖齐全、签名成功（=Publisher 一致）、
签名完整性可校验。

## 8. 踩过的坑（都钉在 `tests/check_msix.py` 里）

| 坑 | 症状 | 判据 |
|---|---|---|
| **XML 注释里出现 `--`** | `makeappx` 报 `C00CEE23`，指到注释某行（写着 `--selftest` 的地方） | §2.2 |
| `windows.appExecutionAlias` 放错命名空间 | `C00CE169`：`uap`/`uap10` 的枚举里都没有它 | §2.21/§2.22 |
| **MSIX 会把文件名百分号编码** | 包里是 `Lorem%20ipsum.txt`，直接比文件名会得到一堆「缺一个多一个」的假差异 | §5（zipfile 比字节时 unquote） |
| 块映射里用**反斜杠** | `AppxBlockMap.xml` 的 `Name="EtymologyRAG\…"`，用 `/` 比会全判「没覆盖」 | §5 |
| `makeappx unpack` 往**已存在**目录解包会挂死 | 6 分钟无输出、进程不退出、RSS 不变 | 改用 `zipfile` 直读；`run()` 一律带 `timeout` |
| `certreq` 输出的文件 PEM 标签写成 `NEW CERTIFICATE REQUEST` | 内容是证书、标签是请求；按标签判断会以为签失败了 | 公钥另按指纹从库里导出 |
| `certutil` **不覆盖**已存在的导出文件 | `0x80070050`（`ERROR_FILE_EXISTS`），重跑打包必踩 | 先导临时名再 `os.replace` |
| `certutil -store My "<主题名>" out.cer` | `0x80070057`：certid 只接受索引/序列号/哈希，**不接受主题名** | 解析 store 里的 40 位十六进制 |
| `signtool verify /r <文件>` | `/r` 接的是**主题名**不是证书路径；且自签根未受信时 `/pa` 必然失败 | 把「根未受信」与「签名坏了」分开判 |

## 9. 商店发行（Microsoft Store）

> 一句话：**走商店的 MSIX 不需要我们买证书** —— 商店在通过认证后用微软证书**重签**、并**替换**包上原有的签名；
> 但这张「担保」只对商店发出去的那个包有效，**搬不到我们自己的 `Setup.exe` 上**。

### 9.1 三条渠道，谁签名

| 渠道 | 谁签 | 要不要 ¥600 证书 |
|---|---|---|
| 商店，MSIX / AppX（`.msix` `.msixbundle` `.msixupload` 都收） | **微软签**（认证后自动重签，替换原签名） | **不要** |
| 商店，MSI / EXE（Win32 应用提交） | **自己签**，商店**不**重签 | 要 |
| 非商店（官网下载、侧载、企业部署） | 自己签 | 要 |

官方原话（`learn.microsoft.com/windows/apps/publish/publish-your-app/msix/app-package-requirements`）：

> Your MSIX and AppX packages don't have to be signed with a certificate rooted in a trusted certificate authority
> when submitting to the Microsoft Store. The Microsoft Store will automatically re-sign your MSIX/AppX packages
> with a Microsoft certificate during the publishing process after your app passes certification.

同页还写明三条边界：不需要 `.pfx` / `.cer`，不需要 USB token 或 HSM；
**商店会替换包上已有的签名**；**MSI / EXE 不在重签范围内**。

### 9.2 「不给证书，只替包签名」——这个区别很实际

商店**不会发任何证书给我们**，手上拿不到可复用的签名材料。数字签名是**包级**的：
对整包字节算哈希再绑身份，改一个字节就失效。所以：

· 微软签的那个 `.msix` 从别的途径拿到也能装（证书链到微软根），但那是**商店发的货**，不是我们的分发渠道；
· **不可能**把微软的签名挪到 `EtymologyRAG-Setup-11.90.0.0.exe` 或词库包 `EtymologyRAG-Data-2026.11.exe` 上；
· 自己递出去的任何 exe / msi / msix，**没签就是没签**，SmartScreen 照拦。

### 9.3 ⚠️ 买证书 ≠ 装上不弹警告

证书只解决「发布者是谁」，不解决「这软件安全不安全」。2024 年起 EV 证书的**即时放行取消**了，
OV 与 EV 一样要靠**声誉累积**，新证书前期照样会弹「此应用不常见，可能有害」。

| 渠道 | 第一天安装的体验 |
|---|---|
| 商店 MSIX | 干净，无警告（SmartScreen 根本不介入） |
| 官网 exe / msi + 自己的 OV/EV | 显示发布者名，但**可能仍弹**「不常见」，直到有声誉 |
| 官网 exe / msi + 无签名 | 「未知发布者」+ 蓝色拦截框，要点「仍要运行」 |

所以「只走商店能省掉证书」省的不止 ¥600，还省掉「声誉从零开始攒」那段难受期。

### 9.4 注册费：个人现在免费

· **个人开发者**：新流程**免注册费**（政府证件 + 自拍验证），覆盖近 200 个市场；
  入口必须是 `storedeveloper.microsoft.com` → Individual developer (free)。
· **公司账户**：仍 **$99 一次性**（要 DUNS 编号或人工填企业信息）。
· ⚠️ 从 **Partner Center 直接进**会落到**旧流程**，旧流程仍收 $19 —— 别从这个入口进。

### 9.5 上架前必须改的（跟证书无关，是身份）

| 项 | 现状 | 商店要求 |
|---|---|---|
| `Identity/Name` | `EtymologyRAG.Desktop` | 必须等于 Partner Center 分配的 `Package/Name`（形如 `12345ABC.EtymologyRAG`），**逐字符、区分大小写** |
| `Identity/Publisher` | `CN=EtymologyRAG contributors` | 必须等于 Partner Center 的 `Publisher`（个人账户形如 `CN=<publisherId GUID>`） |
| `PublisherDisplayName` | `EtymologyRAG contributors` | 必须等于 Partner Center 里的显示名 |
| `Identity/Version` | `11.90.0.0` | **合规**：第四段必须留 `0`（商店保留），前三段 0–65535、第一段非 0 |

改法：`build/windows/msix/identity.json` 是**唯一来源**（`AppxManifest.xml.in` 只是模板，`{{...}}` 由它填）。

· ⚠️ `Package/Name` 在商店创建应用时分配，**之后不可改**，要一次定对。
· ⚠️ `tests/check_msix.py` 按 `identity.json` **动态**断言（§1 / §2），所以改身份不会被它拦红；
  但 §6 的启动器写路径用例里有一处硬编码的 `EtymologyRAG.Desktop`，要跟着改。

上架还要补（都**还没做**）：WACK（Windows App Certification Kit）认证测试、至少 1 张截图、
年龄分级问卷、隐私政策 URL、商店描述里写明 online 翻译需要联网。
`runFullTrust` 属**受限能力**（清单里已有，桌面应用打包必需），提交时需说明用途。

### 9.6 词库怎么办（商店渠道下最大的取舍）

商店只发 MSIX，**不收** `EtymologyRAG-Data-2026.11.exe` 这种额外安装包。三条路：

| 方案 | 好处 | 代价 |
|---|---|---|
| **词库打进 MSIX** | 商店签名把词库一起担保；装完即离线可用，全程不弹窗；一次下载 | 词库每变一次要重发 ~900 MB 整包（V11.89 就变过一次）；推翻 §1「词库不进包」 |
| **首启动从自己服务器下** | 不必重发大包 | 长期维护带宽与存储；与「离线词典」定位冲突；商店对「必须联网才能用」审查更严 |
| 现状（另外下个 exe） | 零改动 | **商店渠道下走不通**；且那个 830 MB 的 exe 会被 SmartScreen 再拦一次 |

体积上**不是**被限制卡住 —— 单包上限 **25 GB**（见 §1 的注），我们 4.570 GiB 只占 **19.6%**。

**2026-10-21 实测**（探针：把 11.90 的包解开 → 硬链接挂上 9 个库 → `makeappx pack` 重打，
全程不碰生产产物、不复制 4.5 GB）：

| 项 | 值 |
|---|---|
| 单文件 4 GiB 墙 | **不存在**。`vocabulary.db` **4.234 GiB** 被 makeappx 直接收下 |
| 原始内容 | 4,906,573,824 B = **4.570 GiB**（9 个库） |
| 打出来的包 | **934,920,748 B = 891.6 MiB = 0.935 GB** |
| 压缩率 | **5.25 : 1**（主库单独 5.99 : 1；`collocations.db` 只有 2.10 : 1） |
| 打包耗时 | **167.2 s**；同机 Inno `zip/9` 打同一批库要 **575.5 s** —— makeappx 快 3.4 倍、压缩率略差 |
| 与现状对比 | 现在「18.7 MiB + 832.9 MiB 两个包」= 851.6 MiB；进包后一个 **891.6 MiB**，**净增 40 MiB（+4.7%）** |

所以「会不会太大」的答案是：**总量几乎不变，只是合成一个包。** 891.6 MiB 里 **723 MiB 全是主库**
（`vocabulary.db` 压缩后 758,412,925 B），其余 8 个库加起来只有 154 MB。

附带两个正面结论（都是实测/查证得来，不是推测）：

· 包内目录只读**不是**障碍：主库 `journal_mode` 是 **`delete`**（不是 WAL），只读打开不会去建 `-wal`/`-shm`；
  而且 `web_service/opendb.py` 的主库**本来就是 `mode=ro`**（`db_guard.py` 第 20 行的铁律）。
· 词库进包后**卸载更干净**：现在词库在 `%LOCALAPPDATA%\EtymologyRAG\data`（包容器外），MSIX 卸载
  **不清**它，会残留 4.57 GB；进了包则随包删除。

选哪条是产品决策，**尚未定**。

### 9.7 还没验证的（诚实清单）

· **没有**注册开发者账户 → `Package/Name` 与 `Publisher` 的真实值都还不知道；
· **没有**跑过 WACK，也**没有**提交过任何包；本机 MSIX 只验到「签名完整 / 清单 11.90.0.0 / 119 文件回读一致」，
  **没有真装过**（需要管理员 + 开发人员模式）；
· 9.3 表格里「商店版开箱无警告」是从官方文档推的，**没有**真机装商店版验证。

## 10. 相关文件

| 文件 | 作用 |
|---|---|
| `build/windows/make_msix.py` | 打包 + 回读校验 + 签名（唯一入口） |
| `build/windows/msix/AppxManifest.xml.in` | 清单模板（`{{TOKEN}}` 由脚本填） |
| `build/windows/msix/identity.json` | **包身份唯一来源**（Name / Publisher / 显示名 / 最低系统） |
| `build/windows/msix/gen_assets.py` | 从 `app.ico` 生成 PNG 资产（零依赖：自己解 ICO、自己写 PNG） |
| `build/windows/msix/assets/` | 生成好的 PNG（提交进仓库，守卫逐像素比对 ico） |
| `build/windows/msix/install_dev.ps1` | 自签证书的本机安装（管理员） |
| `tests/check_msix.py` | 85 项守卫（7 段） |
| `tests/_falsify_v1185.py` | 假绿检验（变异 → 必须变红） |
