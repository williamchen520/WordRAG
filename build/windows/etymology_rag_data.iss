; ============================================================================
; EtymologyRAG —— 词库包（Inno Setup 6）
;
; 用法（在仓库根目录）：
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build\windows\etymology_rag_data.iss
;
; 这个包做的事只有一件：把 data\ 下**白名单里的 9 个词库**装到 {app}\data。
; 程序本体由 etymology_rag.iss 安装（两个包共用一个安装目录，但是两个卸载项）。
;
; 三条硬约束：
;   1. **必须后装**：程序没装就提示"请先装程序"，然后退出（不要装到一个空目录）。
;   2. **白名单制**：绝不写 Source: "..\..\data\*.db" —— 那个通配符会把
;      data\vocab_user.db（开发者自己的单词本）和 translation_tm.db（翻译记忆）
;      一起发给所有用户。这是隐私事故，而且在开发机上永远看不出来。
;   3. 卸载时默认**不删**词库（4.9 GB 下回来要重下 3 GB），只弹一次询问。
; ============================================================================

#define MyAppName "EtymologyRAG"
#define MyAppExeName "EtymologyRAG.exe"
#define MyAppPublisher "EtymologyRAG contributors"
#define MyAppUrl "https://gitee.com/williamsucas/etymology-rag"

; 词库版本：只在数据重建时改这一行（推荐格式 年.月）
#define DataVersion "2026.10"

; 程序包的 AppId（用来在注册表里找到它的安装位置）
#define ProgAppId "{7E1C4B2A-5D3F-4A8B-9C21-8F0E6D4A1B77}"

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
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppUrl}
; 目录由程序包的安装位置决定（[Code] 里读注册表），所以不显示目录页
DefaultDirName={localappdata}\Programs\{#MyAppName}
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
var
  gProgramDir: String;

// 程序装在哪？先查注册表（程序包的卸载键里存着 InstallLocation），
// 查不到再退回默认目录。两处都没有 = 还没装程序。
function ResolveProgramDir(var Dir: String): Boolean;
begin
  Result := RegQueryStringValue(HKCU,
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#ProgAppId}_is1',
    'InstallLocation', Dir);
  if (not Result) or (Dir = '') then
  begin
    Dir := ExpandConstant('{localappdata}\Programs\{#MyAppName}');
    Result := FileExists(Dir + '\{#MyAppExeName}');
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := False;
  if not ResolveProgramDir(gProgramDir) then
  begin
    MsgBox('没有找到 EtymologyRAG 程序。' + #13#10 + #13#10 +
           '请先安装程序包（EtymologyRAG-Setup-*.exe），装完再运行本安装程序。',
           mbError, MB_OK);
    Exit;
  end;
  if not FileExists(gProgramDir + '\' + '{#MyAppExeName}') then
  begin
    MsgBox('程序目录里找不到 EtymologyRAG.exe：' + #13#10 + gProgramDir + #13#10 + #13#10 +
           '请重装程序包后再试。', mbError, MB_OK);
    Exit;
  end;
  Result := True;
end;

// 把安装目录对齐到程序所在目录（用户当初改过安装路径也能对上）
procedure InitializeWizard();
begin
  if gProgramDir <> '' then
    WizardForm.DirEdit.Text := gProgramDir;
end;

// 卸载：默认保留词库（重下 3 GB 很贵），问一次再决定
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if MsgBox('是否同时删除词库？' + #13#10 + #13#10 +
              '词库约 4.9 GB，删除后不可恢复（要重新下载）。' + #13#10 +
              '如果只是升级程序，请选"否"。',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{app}\data'), True, True, True);
  end;
end;
