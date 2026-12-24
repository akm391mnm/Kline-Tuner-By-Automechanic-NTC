#define AppName "Kline Tuner By Automechanic NTC"
#define AppVersion "0.6"

[Setup]
AppId=KlineTunerByAutomechanicNTC
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\KlineTuner
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=KlineTuner_Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\KlineTuner.exe
WizardStyle=modern

[Types]
Name: "full"; Description: "โปรแกรม + ไดรเวอร์ FTDI"
Name: "app"; Description: "เฉพาะโปรแกรม"

[Components]
Name: "main"; Description: "โปรแกรม Kline Tuner"; Types: full app; Flags: fixed
Name: "driver"; Description: "ไดรเวอร์ชิป FTDI (สาย FT232RL)"; Types: full

[Files]
Source: "dist\KlineTuner.exe"; DestDir: "{app}"; Components: main; Flags: ignoreversion
Source: "driver\ftdi\*"; DestDir: "{tmp}\ftdi"; Components: driver; Flags: recursesubdirs deleteafterinstall

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\KlineTuner.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\KlineTuner.exe"

[Run]
Filename: "{sys}\pnputil.exe"; Parameters: "/add-driver ""{tmp}\ftdi\*.inf"" /install"; Components: driver; StatusMsg: "กำลังติดตั้งไดรเวอร์ FTDI..."; Flags: runhidden waituntilterminated
Filename: "{app}\KlineTuner.exe"; Description: "เปิดโปรแกรม"; Flags: postinstall nowait skipifsilent
