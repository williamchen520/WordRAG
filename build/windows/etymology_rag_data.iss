; ============================================================================
; EtymologyRAG —— 词库包（Inno Setup 6）
;
; 用法（在仓库根目录）：
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build\windows\etymology_rag_data.iss
;
; 这个包做的事只有一件：把 data\ 下**白名单里的 9 个词库**装到
;   %LOCALAPPDATA%\EtymologyRAG\data
; 程序本体由 etymology_rag.iss（Inno 版）或 msix\（MSIX 版）安装；
; 两条渠道都从上面那个位置读词库 —— 它就是 launcher.data_candidates() 的第 2 条。
;
; 为什么固定装到 %LOCALAPPDATA%\EtymologyRAG\data，而不是「装到程序旁边」：
;   MSIX 版的程序在 WindowsApps\ 下，那个目录**只读**，4.56 GB 放不进去；
;   装到程序旁边 = MSIX 用户永远拿不到词库。
;   而 %LOCALAPPDATA%\EtymologyRAG 两条渠道都可写、都在候选表里，
;   程序升级也不会重写这 4.56 GB。
;   （V11.85 之前固定装到 %LOCALAPPDATA%\Programs\EtymologyRAG\data，且
;     安装前强制检查程序是否已装 —— 前者对 MSIX 版不可写，后者直接拒绝运行。）
;
; 三条硬约束：
;   1. **白名单制**：绝不写 Source: "..\..\data\*.db" —— 那个通配符会把
;      data\vocab_user.db（开发者自己的单词本）和 translation_tm.db（翻译记忆）
;      一起发给所有用户。这是隐私事故，而且在开发机上永远看不出来。
;   2. **不要求程序已经装好**：词库先装、程序后装是合法顺序；更要紧的是
;      MSIX 版不在注册表里写 InstallLocation，任何「先查程序在哪」的做法
;      都会把 MSIX 用户挡在门外。
;   3. 卸载时默认**不删**词库（4.56 GB 重新下载很贵），只弹一次询问。
; ============================================================================

#define MyAppName "EtymologyRAG"
#define MyAppPublisher "EtymologyRAG contributors"
#define MyAppUrl "https://gitee.com/williamsucas/etymology-rag"

; 词库版本：只在数据重建时改这一行（推荐格式 年.月）
; 这是版本号的**唯一出处**：build/windows/make_data_version.py 也从这里读，
; 由它写进 data/DATA_VERSION.json。
#define DataVersion "2026.10"

#define DataSrc AddBackslash(SourcePath) + "..\..\data"

#if !FileExists(AddBackslash(DataSrc) + "unified_db\vocabulary.db")
  #error 找不到主库 data\unified_db\vocabulary.db —— 词库包必须在有完整数据的机器上编译
#endif

[Setup]
; 与程序包**不同的** AppId：两个独立卸载项，卸载程序不会连带删词库
AppId={{7E1C4B2A-5D3F-4A8B-9C21-8F0E6D4A1B78}
AppName={#MyAppName} 词库
AppVersion={#DataVersion}
AppVerName={#MyAppName} 词库 {#DataVersion}
; V11.85：显式给出 VS_FIXEDFILEINFO 的数值版本（理由同 etymology_rag.iss）。
;   数据版本是「年.月」两段，Inno 会补成 2026.10.0.0。
VersionInfoVersion={#DataVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppUrl}
; 目录**固定**、不显示目录页：launcher 只在几个固定候选里找词库，
; 允许改路径就等于允许「装完却找不到」。{app} = %LOCALAPPDATA%\EtymologyRAG，
; 所以 [Files] 里的 DestDir: "{app}\data" 最终落在候选表的第 2 条上。
DefaultDirName={localappdata}\{#MyAppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=_out\installer
OutputBaseFilename=EtymologyRAG-Data-{#DataVersion}
SetupIconFile=app.ico
WizardStyle=modern
; ⚠️ 压缩档是**实测选出来的**，不是照抄模板（2026-10-21 本机实测，数据见下表）。
;   主库 4.22 GB，SQLite 页里大量重复/填充，实测压缩率 **6.24:1**
;   （120 块 × 2 MB 均匀采样；分块 2.42–19.94:1，中位 6.64）。
;
;   | 档位            | 速度      | 全量构建   | 产物   |
;   |-----------------|-----------|-----------|--------|
;   | lzma2/max       | 2.88 MB/分 | ~11 小时  | ~0.5 GB |
;   | lzma2/normal    | ~0.8 MB/s | ~90 分钟   | ~0.55 GB |
;   | zip/9（deflate）| 18.5 MB/s | **~5 分钟** | ~0.7 GB |
;
;   词库一年才重建几次，**构建时间比那 0.2 GB 下载量更贵**，所以取 zip/9。
;   想要更小的产物把下面一行换成 `lzma2/normal`（慢 18 倍，省约 0.2 GB）；
;   **不要用 max** —— 11 小时没人会等，实际结果就是「没人重新构建过」。
Compression=zip/9
; 单个 4.5 GB 的库用 solid 会把整条流读进内存做字典（编译可能吃 8–16 GB 内存）——
; 刻意关掉。代价是压缩率略低，换来"能编译得出来"。
SolidCompression=no
MinVersion=10.0.17763

[Files]
; ── 主库（4.2 GiB）──────────────────────────────────────────────────────────
Source: "{#DataSrc}\unified_db\vocabulary.db"; DestDir: "{app}\data\unified_db"; Flags: ignoreversion
; ── 八个小库（合计 ≈344 MiB）────────────────────────────────────────────────
Source: "{#DataSrc}\ecdict.db";       DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\collocations.db"; DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\word_family.db";  DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\oewn.db";         DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\wordfreq.db";     DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\cmudict.db";      DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\polarity.db";     DestDir: "{app}\data"; Flags: ignoreversion
Source: "{#DataSrc}\degree_scale.db"; DestDir: "{app}\data"; Flags: ignoreversion
; ── 可选：数据版本描述（构建脚本生成；没有就跳过）──────────────────────────
Source: "{#DataSrc}\DATA_VERSION.json"; DestDir: "{app}\data"; \
    Flags: ignoreversion skipifsourcedoesntexist

; ⚠️ 以下两个文件**故意不在上面**，永远不要加进来：
;      {#DataSrc}\vocab_user.db        ← 开发者自己的单词本
;      {#DataSrc}\translation_tm.db    ← 开发者的翻译记忆
;    也不要改成 "..\..\data\*.db" 这种通配写法。

[Code]
// 这里**故意没有** InitializeSetup：以前它强制要求「程序已装、且能在注册表里
// 找到 InstallLocation」，结果 MSIX 版（程序在 WindowsApps 下、注册表里没有这一项）
// 一运行就被弹窗拒绝。词库的落点现在由 DefaultDirName 固定，和程序装在哪无关，
// 所以没有任何前置条件需要检查 —— 先说「什么都没检查」比假装检查更诚实。

// 卸载：默认保留词库（重新下载 4.56 GB 很贵），问一次再决定。
// ⚠️ 只许删 {app}\data。{app} 是 %LOCALAPPDATA%\EtymologyRAG，同一个目录下
//   还有用户的单词本 / 翻译记忆 / 日志 / ai.json —— 写成 DelTree({app}) 就是事故。
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if MsgBox('是否同时删除词库？' + #13#10 + #13#10 +
              '位置：' + ExpandConstant('{app}\data') + #13#10 +
              '约 4.6 GB，删除后不可恢复（要重新下载词库包）。' + #13#10 +
              '如果只是升级程序，请选"否"。',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{app}\data'), True, True, True);
  end;
end;
