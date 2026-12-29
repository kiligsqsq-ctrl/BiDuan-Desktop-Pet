procedure NotifyItemChanged(Event: Integer; Flags: Cardinal; Path: String; Unused: NativeInt);
  external 'SHChangeNotify@shell32.dll stdcall';

// Explorer may keep the old EXE artwork after an in-place upgrade. Change only
// the implicit icon of our existing link, preserving its position and options.
procedure RefreshShortcutIcon(const LinkPath, AppFile, IconFile: String);
var
  Shell, Shortcut: Variant;
  OldIcon: String;
  Info: TFindRec;
begin
  if not FileExists(IconFile) or not FindFirst(LinkPath, Info) then Exit;
  try
    if (Info.Attributes and $411) <> 0 then Exit; // read-only, directory or reparse point
  finally
    FindClose(Info);
  end;
  try
    Shell := CreateOleObject('WScript.Shell');
    Shortcut := Shell.CreateShortcut(LinkPath);
    if CompareText(Shortcut.TargetPath, AppFile) <> 0 then Exit;
    OldIcon := Trim(Shortcut.IconLocation);
    if CompareText(OldIcon, IconFile + ',0') = 0 then
    begin
      NotifyItemChanged($2000, $1005, LinkPath, 0);
      Exit;
    end;
    if (OldIcon <> '') and (OldIcon <> ',0') and
      (CompareText(OldIcon, AppFile + ',0') <> 0) then Exit;
    Shortcut.IconLocation := IconFile + ',0';
    Shortcut.Save;
    NotifyItemChanged($2000, $1005, LinkPath, 0);
  except
    Log('Could not refresh the existing shortcut icon: ' + GetExceptionMessage);
  end;
end;
