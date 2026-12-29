; Exercise the installer helper with disposable links only, never the real desktop.
[Setup]
AppName=BiDuan shortcut check
AppVersion=1.0
DefaultDirName={tmp}\links
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
CloseApplications=no
OutputDir=..\artifacts\station
OutputBaseFilename=verify-shortcut

[Files]
Source: "..\assets\branding\biduan-window.ico"; Flags: dontcopy

[Code]
#include "shortcut_icon.iss"

procedure CurStepChanged(CurStep: TSetupStep);
var
  Shell, Link: Variant;
  Target, Other, Icon, Path: String;
begin
  if CurStep <> ssPostInstall then Exit;
  ExtractTemporaryFile('biduan-window.ico');
  Target := ExpandConstant('{sys}\notepad.exe');
  Other := ExpandConstant('{sys}\cmd.exe');
  Icon := ExpandConstant('{tmp}\biduan-window.ico');
  Path := ExpandConstant('{tmp}\test.lnk');
  Shell := CreateOleObject('WScript.Shell');
  RefreshShortcutIcon(Path, Target, Icon);
  if FileExists(Path) then RaiseException('Recreated a missing shortcut');

  Link := Shell.CreateShortcut(Path);
  Link.TargetPath := Target;
  Link.Arguments := 'test';
  Link.Description := 'Keep this description';
  Link.Save;
  RefreshShortcutIcon(Path, Other, Icon);
  Link := Shell.CreateShortcut(Path);
  if Pos(Icon, Link.IconLocation) > 0 then RaiseException('Edited unrelated shortcut');
  RefreshShortcutIcon(Path, Target, Icon + '.missing');
  Link := Shell.CreateShortcut(Path);
  if Pos(Icon, Link.IconLocation) > 0 then RaiseException('Used a missing icon');
  RefreshShortcutIcon(Path, Target, Icon);
  Link := Shell.CreateShortcut(Path);
  if (CompareText(Link.IconLocation, Icon + ',0') <> 0) or
     (CompareText(Link.TargetPath, Target) <> 0) or
     (Link.Arguments <> 'test') or (Link.Description <> 'Keep this description') then
    RaiseException('Default shortcut migration failed');
  RefreshShortcutIcon(Path, Target, Icon);
  Link := Shell.CreateShortcut(Path);
  if CompareText(Link.IconLocation, Icon + ',0') <> 0 then
    RaiseException('Repeated migration failed');

  Link.IconLocation := Other + ',1';
  Link.Save;
  RefreshShortcutIcon(Path, Target, Icon);
  Link := Shell.CreateShortcut(Path);
  if CompareText(Link.IconLocation, Other + ',1') <> 0 then
    RaiseException('Overwrote custom icon');
  Log('PASS: shortcut icon migration');
end;
