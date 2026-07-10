; NaMoha Stream Deck - Inno Setup installer script
; Build:  ISCC.exe installer.iss   (output: installer\NaMoha_StreamDeck_Setup_4.0.exe)

#define MyAppName "NaMoha Stream Deck"
#define MyAppVersion "4.0"
#define MyAppExeName "NaMoha Stream deck.exe"

[Setup]
AppId={{B3A6F0E2-7C41-4D9A-9B77-2A6E93C40D18}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=NaMoha
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=installer
OutputBaseFilename=NaMoha_StreamDeck_Setup_{#MyAppVersion}
SetupIconFile=namoha.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; \
    GroupDescription: "Additional options:"
Name: "autostart"; Description: "Start with &Windows"; \
    GroupDescription: "Additional options:"; Flags: unchecked

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; \
    Tasks: desktopicon

[Registry]
; Same registry value name the app itself uses for its
; "Start with Windows" setting, so the in-app toggle stays in sync.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; ValueName: "ESP32StreamDeck"; \
    ValueData: """{app}\{#MyAppExeName}"""; Tasks: autostart; \
    Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; remove leftover backup files the app writes next to nothing - config lives
; in %APPDATA%\NaMoha StreamDeck and is intentionally kept on uninstall
Type: files; Name: "{app}\README.md"
