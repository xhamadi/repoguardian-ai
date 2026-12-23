; Inno Setup 6 script. Build with scripts\build-exe.ps1 (it passes /DAppVersion=...).
; STATUS: written on Linux and never compiled. Installs per user, so no administrator rights are needed.
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "RepoGuardian AI"

[Setup]
AppId={{CBB6C85B-52A7-473C-90FF-A078804C7388}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=RepoGuardian AI contributors
DefaultDirName={autopf}\RepoGuardianAI
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=RepoGuardian-AI-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
UninstallDisplayName={#AppName}
DisableProgramGroupPage=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\RepoGuardian\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\RepoGuardian.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\RepoGuardian.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RepoGuardian.exe"; Description: "Start {#AppName} now"; Flags: nowait postinstall skipifsilent

; Uninstalling removes the program only. Your imported repositories and scan history stay in
; %LOCALAPPDATA%\RepoGuardianAI\data until you delete that folder (or use Settings > Delete all repositories first).
