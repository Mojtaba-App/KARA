; Windows installer for KARA. Upgrade in place by keeping a stable AppId.

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif

#define MyAppName "کارا"
#define MyAppNameLatin "KARA"
#define MyAppPublisher "KARA"
#define MyAppURL "https://github.com/Mojtaba-App/KARA"
#define MyAppExeName "KARA.exe"

[Setup]
AppId={{8F3C2A91-6B47-4E1D-9A55-7C1E4B8D2F60}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\Programs\{#MyAppNameLatin}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist\windows
OutputBaseFilename=KARA-Setup-{#MyAppVersion}
SetupIconFile=kara.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousGroup=yes
DirExistsWarning=no
DisableDirPage=auto
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppNameLatin}
VersionInfoCompany={#MyAppPublisher}
MinVersion=10.0
ShowLanguageDialog=no
UninstallDisplayName={#MyAppName}

[Languages]
Name: "farsi"; MessagesFile: "Farsi.isl"

[Tasks]
Name: "desktopicon"; Description: "ایجاد میانبر روی دسکتاپ"; GroupDescription: "میانبرها:"; Flags: unchecked

[Files]
Source: "..\dist\windows\KARA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "اجرای کارا"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; User data stays in the Qt application folders. The uninstaller removes only program files.
