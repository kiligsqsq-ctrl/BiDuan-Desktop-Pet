#define AppName "彼端 · 窗边"
#define ExeName "BiDuanWindow.exe"
#define ShortcutIcon "_internal\assets\branding\biduan-window.ico"
#ifndef BuildVersion
  #error Please define BuildVersion from app_version.py
#endif
#ifndef PackageRoot
  #error Please define PackageRoot
#endif
[Setup]
AppId={{93AC949C-2146-42E8-A206-3F4840382EE4}
AppName={#AppName}
AppVersion={#BuildVersion}
AppVerName={#AppName} {#BuildVersion}
AppPublisher=彼端
DefaultDirName={localappdata}\Programs\BiDuanWindow
UsePreviousAppDir=yes
DisableDirPage=auto
AllowCancelDuringInstall=no
SetupMutex=Local\BiDuanWindow-Installer
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=BiDuan_Window_Setup_{#BuildVersion}_x64
SetupIconFile=..\assets\branding\biduan-window.ico
UninstallDisplayIcon={app}\{#ExeName}
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
RestartApplications=no
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
VersionInfoVersion={#BuildVersion}.0
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} 安装程序
UsePreviousTasks=yes
[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
[Files]
Source: "{#PackageRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"; IconFilename: "{app}\{#ShortcutIcon}"; AppUserModelID: "BiDuan.WindowSeat"; Check: ShouldCreateIcon('{autoprograms}')
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; IconFilename: "{app}\{#ShortcutIcon}"; Tasks: desktopicon; AppUserModelID: "BiDuan.WindowSeat"; Check: ShouldCreateIcon('{autodesktop}')
[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "BiDuanWindow"; Flags: uninsdeletevalue
[Run]
Filename: "{app}\{#ExeName}"; Description: "启动彼端 · 窗边"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#ExeName}"; Flags: nowait skipifnotsilent; Check: ShouldReopen
Filename: "{app}\{#ExeName}"; Parameters: "--tray"; Flags: nowait skipifnotsilent; Check: ShouldReopenInTray

[Code]
const
  UninstallRoot = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\';
  LegacyKey = '{57AFB5DA-AD72-4BC4-9A8F-6CF53EE6F9F4}_is1';
  CurrentKey = '{93AC949C-2146-42E8-A206-3F4840382EE4}_is1';

var
  Upgrading: Boolean;

function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:BDUPDATE|0}') = '1';
end;

function ShouldCreateIcon(const Folder: String): Boolean;
begin
  Result := (not Upgrading) and (not IsUpdate) and (not WizardNoIcons) and
    ((not WizardSilent) or (ExpandConstant('{param:BDCREATEICONS|0}') = '1')) and
    (not FileExists(ExpandConstant(Folder + '\{#AppName}.lnk')));
end;

#include "shortcut_icon.iss"

procedure CurStepChanged(CurStep: TSetupStep);
var
  AppFile, IconFile: String;
begin
  if (CurStep <> ssPostInstall) or (not Upgrading) then Exit;
  AppFile := ExpandConstant('{app}\{#ExeName}');
  IconFile := ExpandConstant('{app}\{#ShortcutIcon}');
  RefreshShortcutIcon(ExpandConstant('{autodesktop}\{#AppName}.lnk'), AppFile, IconFile);
  RefreshShortcutIcon(ExpandConstant('{autoprograms}\{#AppName}.lnk'), AppFile, IconFile);
end;

function ShouldReopen: Boolean;
begin
  Result := IsUpdate and (ExpandConstant('{param:BDREOPEN|0}') = '1');
end;

function ShouldReopenInTray: Boolean;
begin
  Result := IsUpdate and (ExpandConstant('{param:BDREOPEN|0}') = '2');
end;

function LegacyInstalled: Boolean;
begin
  Result := RegKeyExists(HKCU, UninstallRoot + LegacyKey) or
    RegKeyExists(HKLM32, UninstallRoot + LegacyKey) or
    RegKeyExists(HKLM64, UninstallRoot + LegacyKey);
end;

function IsBusy(const AppFile: String): Boolean;
var
  Probe: TFileStream;
begin
  Result := False;
  if FileExists(AppFile) then
  begin
    try
      Probe := TFileStream.Create(AppFile, fmOpenReadWrite or fmShareExclusive);
      Probe.Free;
    except
      Result := True;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  AppFile, Previous, OldVersion: String;
  OldNumber, NewNumber: Int64;
  WaitCount: Integer;
begin
  Result := '';
  if LegacyInstalled then
  begin
    Result := '已安装早期版彼端。请先从 Windows「已安装的应用」卸载旧版彼端（保留存档），再继续安装。';
    Exit;
  end;
  Upgrading := RegQueryStringValue(HKCU, UninstallRoot + CurrentKey, 'InstallLocation', Previous) and (Previous <> '');
  if Upgrading then
  begin
    if CompareText(RemoveBackslashUnlessRoot(Previous), RemoveBackslashUnlessRoot(ExpandConstant('{app}'))) <> 0 then
    begin
      Result := '彼端已安装在 ' + Previous + '，请在该目录覆盖升级。';
      Exit;
    end;
  end
  else if IsUpdate then
  begin
    Result := '未找到原安装位置，请使用完整安装包。';
    Exit;
  end;
  AppFile := ExpandConstant('{app}\{#ExeName}');
  if GetVersionNumbersString(AppFile, OldVersion) and StrToVersion(OldVersion, OldNumber)
    and StrToVersion('{#BuildVersion}', NewNumber) and (ComparePackedVersion(OldNumber, NewNumber) > 0) then
  begin
    Result := '本机彼端版本更新，已阻止降级。';
    Exit;
  end;
  WaitCount := 0;
  while IsUpdate and IsBusy(AppFile) and (WaitCount < 100) do
  begin
    Sleep(200);
    WaitCount := WaitCount + 1;
  end;
  if IsBusy(AppFile) then
    Result := '安装目录不可写或彼端仍在运行。请在右下角托盘中「退出彼端」，检查目录后重试。';
end;
