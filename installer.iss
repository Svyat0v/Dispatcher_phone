#define MyAppName "Dispatcher Phone"
#define MyAppVersion "1.0.0"
#define MyAppExeName "DispatcherPhone.exe"

[Setup]
AppId=DispatcherPhone.MUP
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Dispatcher Phone

DefaultDirName={localappdata}\Programs\DispatcherPhone
DefaultGroupName={#MyAppName}

PrivilegesRequired=lowest
DisableProgramGroupPage=yes

OutputDir=installer
OutputBaseFilename=DispatcherPhone_Setup_v1.0.1

SetupIconFile=assets\dispatcher.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Files]
Source: "dist\DispatcherPhone\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Dispatcher Phone"; Filename: "{app}\{#MyAppExeName}"
Name: "{userdesktop}\Dispatcher Phone"; Filename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить Dispatcher Phone"; Flags: nowait postinstall skipifsilent