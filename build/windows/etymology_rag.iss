; ============================================================================
; EtymologyRAG —— 程序包（Inno Setup 6）
;
; 用法（在仓库根目录）：
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build\windows\etymology_rag.iss
;
; 前置条件：**先跑 PyInstaller**，产物必须在 build\windows\_out\EtymologyRAG\
;          （AppVersion 从 exe 的版本资源里读，没有 exe 会直接编译失败）
;
; 设计要点（改动前先读 docs/WINDOWS_PACKAGING_PLAN.md）：
;   1. 按用户安装（PrivilegesRequired=lowest）—— 装到 %LOCALAPPDATA%\Programs，
;      不需要管理员密码。前提是可写的东西（单词本/翻译记忆/日志/ai.json）
;      全在 %LOCALAPPDATA%\EtymologyRAG，安装目录可以是只读的。
;   2. **本包不含词库**。词库（4.9 GB）由 etymology_rag_data.iss 装到 {app}\data，
;      运行时靠 ETYMOLOGY_DATA_DIR 接过去（launcher.py 负责设）。
;      所以本包的 [Files] 里有 Excludes: "data\*" —— 就算有人手滑把 data 拷进 _out
;      也不会打进来，更不会在卸载时被删掉。
;   3. **卸载不删 data\，也不删用户数据**。Inno 默认只删自己装过的文件，
;      所以只要不写 "{app}" 通配的 [UninstallDelete]，词库就是安全的。
; ============================================================================

#define MyAppName "EtymologyRAG"
#define MyAppExeName "EtymologyRAG.exe"
#define MyAppPublisher "EtymologyRAG contributors"
#define MyAppUrl "https://gitee.com/williamsucas/etymology-rag"

; 源码目录 = 本 .iss 所在目录下的 _out\EtymologyRAG
#define BuiltDir AddBackslash(SourcePath) + "_out\EtymologyRAG"

#if !FileExists(AddBackslash(BuiltDir) + MyAppExeName)
  #error 找不到 build\windows\_out\EtymologyRAG\EtymologyRAG.exe —— 请先运行 PyInstaller（见 README「Windows 打包」）
#endif

; 版本号从 exe 的版本资源读 → 与 app.js 的 APP_VERSION 同源（.spec 生成时已对齐）
#define MyAppVersion GetVersionNumbersString(AddBackslash(BuiltDir) + MyAppExeName)

[Setup]
; AppId 必须与词库包不同（两个独立的卸载项）
AppId={{7E1C4B2A-5D3F-4A8B-9C21-8F0E6D4A1B77}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppUrl}
AppSupportURL={#MyAppUrl}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableDirPage=no
; 按用户安装：不要管理员权限，也不碰 {pf}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=_out\installer
OutputBaseFilename=EtymologyRAG-Setup-{#MyAppVersion}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
WizardStyle=modern
; 程序包很小（≈55 MB），solid 能省一点；词库包那边必须关掉（见那个文件）
Compression=lzma2/max
SolidCompression=yes
; 没有代码签名证书 → 保留默认，README 里已写明 SmartScreen 会拦一次
MinVersion=10.0.17763

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务:"

[Files]
; 只装 PyInstaller 的产物；data\ 一律排除（词库归词库包）
Source: "{#BuiltDir}\*"; DestDir: "{app}"; \
    Excludes: "data\*"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 {#MyAppName}"; \
    Flags: nowait postinstall skipifsilent

[Code]
// ---------------------------------------------------------------------------
// VC++ 运行库：PyInstaller 通常会把 vcruntime140.dll 收进 _internal\，
// 那就什么都不用做。只有目标机报 0xc000007b / 缺 msvcp140.dll 才需要提示。
// 刻意**不**静默安装 redist：安装包已经够大，"装不上"更难查。
// ---------------------------------------------------------------------------
function VCRuntimePresent: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\_internal\vcruntime140.dll'))
         or FileExists(ExpandConstant('{sys}\vcruntime140.dll'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not VCRuntimePresent then
      MsgBox('未检测到 Microsoft Visual C++ 运行库（vcruntime140.dll）。' + #13#10 +
             '程序可能无法启动。请安装 "Microsoft Visual C++ 2015-2022 x64 运行库" 后重试。',
             mbInformation, MB_OK);
  end;
end;

// ⚠️ 不要加这样的行 —— 它会在"只想升级程序"时把 4.3 GB 词库一起删掉：
//   [UninstallDelete]
//   Type: filesandordirs; Name: "{app}"
// 词库由词库包安装，Inno 本来就不会动它。
