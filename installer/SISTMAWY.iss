; SISTMAWY installer (Inno Setup 6).
; Build: run build_exe.bat first, then build_installer.bat
; (or compile this file with ISCC.exe). Output: Output\SISTMAWY-Setup-1.0.0.exe
;
; Per-user install (no admin rights needed on a shop PC):
;   Program : %LOCALAPPDATA%\Programs\SISTMAWY
;   Data    : %LOCALAPPDATA%\SISTMAWY   (created by the app, NOT here)
; Uninstall removes the program only. Shop data, logs and backups in
; %LOCALAPPDATA%\SISTMAWY are deliberately left untouched, so updating
; or reinstalling can never wipe a shop's database.

#define MyAppName "SISTMAWY"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "SISTMAWY"
#define MyAppExeName "SISTMAWY.exe"

[Setup]
; Keep this AppId forever: it is how Windows recognises upgrades.
AppId={{E49037CE-DD6A-4228-B982-1C18A8673604}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=SISTMAWY-Setup-{#MyAppVersion}
SetupIconFile=..\SISTMAWY.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; The exe is not code-signed yet: Windows SmartScreen may warn on first
; run ("More info" -> "Run anyway"). Signing is a later, paid step.

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\SISTMAWY\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
