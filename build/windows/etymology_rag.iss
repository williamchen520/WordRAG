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
; V11.85：显式给出 VS_FIXEDFILEINFO 的数值版本。
;   不写这一行时，Inno 只把 11.85.0.0 写进**字符串**字段，数值部分是 0.0.0.0
;   —— 后果是资源管理器「属性 → 详细信息」里 **File version 一栏是空的**
;   （11.79 / 11.80 / 11.81 三个包实测全是 0.0.0.0，这次才查出来）。
VersionInfoVersion={#MyAppVersion}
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
; V11.82：安装第一屏显示 AGPL-3.0 全文（许可协议）。
;   本工程是 AGPL-3.0-or-later，**分发二进制时必须带协议文本**；以前只在源码仓库里有，
;   用户机器上没有 —— 那等于「协议只约束了不装软件的人」。
;   全文 661 行，Inno 会放在一个可滚动的 License 页里，用户点「我接受」才能继续。
LicenseFile=..\..\LICENSE

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务:"

[Files]
; 只装 PyInstaller 的产物；data\ 一律排除（词库归词库包）
Source: "{#BuiltDir}\*"; DestDir: "{app}"; \
    Excludes: "data\*"; \
    Flags: ignoreversion recursesubdirs createallsubdirs
; V11.82：协议全文留在安装目录。改名 .txt 不是装饰 —— 没有扩展名的 LICENSE
;   在资源管理器里双击会用「选择打开方式」的对话框打开，而小白用户到这里已经放弃了。
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 {#MyAppName}"; \
    Flags: nowait postinstall skipifsilent

[Code]
// ---------------------------------------------------------------------------
// 运行库检测（V11.81 第 5/5 项）
//
// 一、为什么**不**静默安装 vc_redist.exe
//   装它要管理员权限，而本包是 PrivilegesRequired=lowest。要么把安装包改成
//   要提权（给小白用户再加一道「是/否」，还会被杀软弹一次），要么在 lowest 下
//   装不起来 —— 两条路都比「随包带 DLL」差。PyInstaller 已经把
//   VCRUNTIME140.dll / VCRUNTIME140_1.dll 收进了 _internal\，程序按 app-local
//   加载，目标机**不需要任何 VC++ redist**。这不是猜的：
//   tests/check_runtime_deps.py 读的是产物的 PE 导入表（29 个二进制 / 202 条
//   导入边），结论是「零缺口」，缺口清单固化在 runtime_deps.json。
//
// 二、那这里检测什么
//   检测「装完之后那两个 DLL 还在不在」。真实会缺的原因基本只有一个：
//   杀毒软件把 DLL 当可疑文件删掉（复制→扫描→删除）。那时程序会报 0xc000007b
//   或直接闪退，而没有任何控制台 —— 用户只会说「装完打不开」。
//   装完当场点名，比事后猜有用。
//
// 三、检测是**静默**的
//   一切正常时不显示任何东西（没有页面、没有按钮、没有提示音）；
//   只有缺文件时才弹一次，并给出两条具体的下一步（白名单 / 装 redist）。
//
// 清单来源：build\windows\runtime_deps.json（由上面的守卫量出来、--freeze 写出）。
// 守卫 §3.5 会逐项核对这里的名字 —— **不许手抄**，也不许只查其中一个。
// ---------------------------------------------------------------------------
function RuntimeFilePresent(const FileName: String): Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\_internal\' + FileName))
         or FileExists(ExpandConstant('{sys}\' + FileName));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Missing: String;
begin
  if CurStep = ssPostInstall then
  begin
    Missing := '';
    if not RuntimeFilePresent('vcruntime140.dll') then
      Missing := Missing + '  vcruntime140.dll' + #13#10;
    if not RuntimeFilePresent('vcruntime140_1.dll') then
      Missing := Missing + '  vcruntime140_1.dll' + #13#10;

    if Missing <> '' then
      // ⚠️ 续行**不要以 `#13#10` 开头**：ISPP 会把「行首的 #」当成预处理指令
      //    （"Unknown preprocessor directive"）。所以 + #13#10 必须挂在上一行末尾。
      MsgBox('安装已完成，但下面这些运行库文件不见了：' + #13#10#13#10 + Missing + #13#10 +
             '程序很可能打不开（最常见的原因是杀毒软件把 DLL 当成可疑文件删了）。' + #13#10 +
             '请把安装目录加入杀毒软件白名单，然后重新运行本安装程序；' + #13#10 +
             '如果仍然不行，再安装「Microsoft Visual C++ 2015-2022 x64 运行库」。',
             mbError, MB_OK);
  end;
end;

// ⚠️ 不要加这样的行 —— 它会在"只想升级程序"时把 4.3 GB 词库一起删掉：
//   [UninstallDelete]
//   Type: filesandordirs; Name: "{app}"
// 词库由词库包安装，Inno 本来就不会动它。
