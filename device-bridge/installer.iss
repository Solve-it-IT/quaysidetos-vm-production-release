; Quayside Device Bridge - Inno Setup installer script
; Built by GitHub Actions (windows-latest) when ISCC is available;
; can also be compiled manually: open this file in Inno Setup 6 and
; press Compile, after building dist\QuaysideDeviceBridge.exe with
; PyInstaller. Customer PC needs NO Python - the .exe bundles it.
;
; Defines (workflow passes these; defaults suit a manual local build):
;   MyAppVersion  e.g. 1.0.0
;   SourceExe     path to QuaysideDeviceBridge.exe
;   OutputDir     where QuaysideDeviceBridge-Setup-v<version>.exe goes

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#ifndef SourceExe
  #define SourceExe "..\dist\QuaysideDeviceBridge.exe"
#endif
#ifndef OutputDir
  #define OutputDir ".."
#endif

#define MyAppName "Quayside Device Bridge"
#define MyAppPublisher "Solve IT"
#define MyAppExeName "QuaysideDeviceBridge.exe"

[Setup]
; Fixed AppId: keep the same for every version so upgrades replace.
AppId={{8F3B2C41-6D5E-4A7B-9C1D-2E4F6A8B0C31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Quayside\DeviceBridge
DefaultGroupName=Quayside
DisableProgramGroupPage=yes
OutputDir={#OutputDir}
OutputBaseFilename=QuaysideDeviceBridge-Setup-v{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Admin: installs to Program Files and adds the firewall rules below.
; Config itself lives in %ProgramData%\Quayside\DeviceBridge (writable
; without admin), created by the bridge on first run.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start Device Bridge automatically when Windows starts (all users)"; GroupDescription: "Auto-start:"

[Files]
Source: "{#SourceExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "config.example.json"; DestDir: "{commonappdata}\Quayside\DeviceBridge"; DestName: "config.json"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "config.example.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\Quayside\DeviceBridge"; Permissions: users-modify

[Icons]
Name: "{group}\Quayside Device Bridge"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{group}\Device Bridge Config Page"; Filename: "http://127.0.0.1:8787/"
Name: "{autodesktop}\Quayside Device Bridge"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{commonstartup}\Quayside Device Bridge"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: autostart

[Run]
; Firewall: let the IND570 (Private network) reach the bridge.
; 15131 = scale Print Client listen port. 8787 = config GUI, bound to
; 127.0.0.1 only by the bridge; rule added for completeness/diagnosis.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Quayside Device Bridge Scale (15131)"" dir=in action=allow protocol=TCP localport=15131 profile=private program=""{app}\{#MyAppExeName}"""; Flags: runhidden waituntilterminated; StatusMsg: "Adding firewall rule for scale port 15131..."
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Quayside Device Bridge GUI (8787)"" dir=in action=allow protocol=TCP localport=8787 profile=private program=""{app}\{#MyAppExeName}"""; Flags: runhidden waituntilterminated; StatusMsg: "Adding firewall rule for config page port 8787..."
Filename: "{app}\{#MyAppExeName}"; Description: "Start Quayside Device Bridge now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Quayside Device Bridge Scale (15131)"""; Flags: runhidden waituntilterminated; RunOnceId: "DelFwScale"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Quayside Device Bridge GUI (8787)"""; Flags: runhidden waituntilterminated; RunOnceId: "DelFwGui"
