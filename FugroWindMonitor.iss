
#define MyAppName "Fugro Wind Monitor"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Fugro Wind Monitor"

[Setup]
AppId={{8D67C4B1-2A93-4F51-9D7A-6B2E5C8F1043}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Fugro Wind Monitor
DefaultGroupName=Fugro Wind Monitor
PrivilegesRequired=lowest
OutputDir=installer_output
OutputBaseFilename=Fugro_Wind_Monitor_Setup
SetupIconFile=installer_files\Fugro_Wind_Monitor.ico
UninstallDisplayIcon={app}\Dashboard\FugroWindMonitorDashboard.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Files]
Source: "installer_files\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Fugro Wind Monitor"; Filename: "{app}\Start_Fugro_Wind_Monitor.bat"; IconFilename: "{app}\Fugro_Wind_Monitor.ico"
Name: "{group}\Stop Fugro Wind Monitor"; Filename: "{app}\Stop_Fugro_Wind_Monitor.bat"; IconFilename: "{app}\Fugro_Wind_Monitor_Close.ico"
Name: "{autodesktop}\Fugro Wind Monitor"; Filename: "{app}\Start_Fugro_Wind_Monitor.bat"; IconFilename: "{app}\Fugro_Wind_Monitor.ico"; Tasks: desktopicon
Name: "{autodesktop}\Stop Fugro Wind Monitor"; Filename: "{app}\Stop_Fugro_Wind_Monitor.bat"; IconFilename: "{app}\Fugro_Wind_Monitor_Close.ico"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\Create_Monitor_Task.ps1"""; Flags: runhidden waituntilterminated
Filename: "{app}\Start_Fugro_Wind_Monitor.bat"; Description: "Launch Fugro Wind Monitor"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Unregister-ScheduledTask -TaskName 'Fugro Wind Monitor - Installed' -Confirm:$false -ErrorAction SilentlyContinue"""; RunOnceId: "RemoveFugroWindMonitorTask"; Flags: runhidden waituntilterminated
