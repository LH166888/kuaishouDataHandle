#define AppName "快手小店数据助手"
#define AppVersion "1.1.0"
#define AppExeName "快手小店数据助手.exe"
[Setup]
AppId={{C1B7D9E4-5D47-4E9C-8F75-1D4B3B80A931}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=kuaishouDataHandle
DefaultDirName={autopf}\KuaishouDataHandle
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist\licensed
OutputBaseFilename=快手小店数据助手-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#AppExeName}
[Languages]
#if FileExists(CompilerPath + "Languages\ChineseSimplified.isl")
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#else
Name: "english"; MessagesFile: "compiler:Default.isl"
#endif
[Messages]
ReadyLabel1=本版需每日登录及设备授权。连续登录错误三次仅锁定助手十分钟。正式下载的解密报表将永久保留。
[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："; Flags: unchecked
[Files]
Source: "..\dist\licensed\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon
[Run]
Filename: "{app}\{#AppExeName}"; Description: "启动 {#AppName}"; Flags: nowait postinstall skipifsilent
