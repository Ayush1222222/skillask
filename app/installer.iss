; The Windows installer, built with Inno Setup: iscc /DVersion=0.2.0 app\installer.iss
[Setup]
AppId={{6E1B7C54-0C5B-4B1E-9A54-5C1A7D5E3A20}
AppName=SkillAsk
AppVersion={#Version}
AppPublisher=SkillAsk
AppPublisherURL=https://github.com/Ayush1222222/skillask
DefaultDirName={autopf}\SkillAsk
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\SkillAsk.exe
OutputDir=dist
OutputBaseFilename=SkillAsk-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Put SkillAsk on the desktop"

[Files]
Source: "dist\SkillAsk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{autoprograms}\SkillAsk"; Filename: "{app}\SkillAsk.exe"
Name: "{autodesktop}\SkillAsk"; Filename: "{app}\SkillAsk.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SkillAsk.exe"; Description: "Open SkillAsk"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and DirExists(ExpandConstant('{localappdata}\SkillAsk')) and not UninstallSilent then
    if MsgBox('Delete Qwen (2.7 GB), your earlier jobs and your saved keys too?', mbConfirmation, MB_YESNO) = IDYES then
      DelTree(ExpandConstant('{localappdata}\SkillAsk'), True, True, True);
end;
