; PolyCite per-user installer (no administrator rights needed). Built by windows/build_win.sh.
; Installs into the same folder as earlier PolyCite versions, so it replaces them; the library (Documents\PolyCite) is kept.
Unicode true
SetCompressor zlib

!define APPNAME "PolyCite"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PolyCite"

Name "${APPNAME}"
Caption "${APPNAME} Setup"
OutFile "out\PolyCite-1.0.0-Setup-windows.exe"
InstallDir "$LOCALAPPDATA\Programs\PolyCite"
InstallDirRegKey HKCU "Software\PolyCite" "InstallDir"
RequestExecutionLevel user
BrandingText "PolyCite 1.0.0"

VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "CompanyName" "Academic Consultant & Publisher"
VIAddVersionKey "FileDescription" "PolyCite Setup"
VIAddVersionKey "FileVersion" "1.0.0"
VIAddVersionKey "ProductVersion" "1.0.0"
VIAddVersionKey "LegalCopyright" "Academic Consultant & Publisher"

!include "MUI2.nsh"
!define MUI_ICON "polycite.ico"
!define MUI_UNICON "polycite.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "wizard.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "wizard.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "header.bmp"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Welcome to PolyCite 1.0.0 Setup"
!define MUI_WELCOMEPAGE_TEXT "PolyCite manages your references and PDFs, formats citations and reference lists in more than 10,000 styles, and formats Word documents. You can read and highlight PDFs inside PolyCite, tag your notes, export summaries to Word or PDF, and watch folders so new PDFs are added automatically.$\r$\n$\r$\nClose PolyCite and Word first. This setup replaces the installed copy and keeps your library.$\r$\n$\r$\nPolyCite runs entirely on your computer. Your library is kept in Documents\PolyCite.$\r$\n$\r$\nNo administrator rights are needed. Click Next to continue."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION StartApp
!define MUI_FINISHPAGE_RUN_TEXT "Start PolyCite now"
!define MUI_FINISHPAGE_TITLE "PolyCite is installed"
!define MUI_FINISHPAGE_TEXT "Start PolyCite from the Start menu or the desktop shortcut. The first start can take up to a minute while Windows checks the new files.$\r$\n$\r$\nTo remove it later: Settings > Apps > Installed apps > PolyCite > Uninstall."

!insertmacro MUI_PAGE_WELCOME

!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!macro STOPRUNNING UN
Function ${UN}StopRunning
  IfFileExists "$INSTDIR\PolyCite.exe" 0 stopped
  retry_stop:
  System::Call 'kernel32::SetEnvironmentVariableW(w "POLYCITE_SETUP_DIR", w "$INSTDIR") i.r0'
  nsExec::ExecToStack /TIMEOUT=20000 `"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$$ErrorActionPreference='Stop'; $$d=$$env:POLYCITE_SETUP_DIR; $$paths=@(($$d+'\PolyCite.exe'),($$d+'\runtime\pythonw.exe'),($$d+'\runtime\python.exe')); $$p=@(Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -in $$paths }); if ($$p | Where-Object { $$_.CommandLine -notmatch ' --background(?:\s|$$)' }) { exit 2 }; foreach ($$h in $$p) { Stop-Process -Id $$h.ProcessId }; exit 0"`
  Pop $0
  Pop $1
  StrCmp $0 0 stopped
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Setup could not confirm that PolyCite is closed. Save your work, quit PolyCite and Word and click Retry." /SD IDCANCEL IDRETRY retry_stop
  Abort
  stopped:
FunctionEnd
!macroend
!insertmacro STOPRUNNING ""
!insertmacro STOPRUNNING "un."

Function StartApp
  Exec '"$INSTDIR\PolyCite.exe"'
FunctionEnd


; ---- reference files (.ris .enw .bib .nbib): "Open with PolyCite"; default only if no other program handles them
!macro AssocExt EXT
  WriteRegStr HKCU "Software\Classes\${EXT}\OpenWithProgids" "PolyCite.Reference" ""
  ReadRegStr $0 HKCR "${EXT}" ""
  StrCmp $0 "" 0 +2
    WriteRegStr HKCU "Software\Classes\${EXT}" "" "PolyCite.Reference"
!macroend
!macro UnAssocExt EXT
  DeleteRegValue HKCU "Software\Classes\${EXT}\OpenWithProgids" "PolyCite.Reference"
  ReadRegStr $0 HKCU "Software\Classes\${EXT}" ""
  StrCmp $0 "PolyCite.Reference" 0 +2
    DeleteRegValue HKCU "Software\Classes\${EXT}" ""
!macroend

Section "PolyCite" SecMain
  SetShellVarContext current
  ; Reuse the registered per-user location even if a different /D was supplied.
  ReadRegStr $0 HKCU "Software\PolyCite" "InstallDir"
  StrCmp $0 "" 0 +2
    StrCpy $0 "$LOCALAPPDATA\Programs\PolyCite"
  StrCpy $INSTDIR $0
  IfFileExists "$INSTDIR\PolyCite.exe" known
  IfFileExists "$INSTDIR\app\*.*" conflict
  IfFileExists "$INSTDIR\runtime\*.*" conflict known
  conflict:
    MessageBox MB_ICONSTOP "This folder contains an unrecognized application. Setup stopped to protect your files." /SD IDOK
    Abort
  known:
  IfFileExists "$INSTDIR\.previous-pc\*.*" conflict
  Call StopRunning
  CreateDirectory "$INSTDIR"
  IfFileExists "$INSTDIR\.stage-pc\*.*" conflict
  SetOutPath "$INSTDIR\.stage-pc"
  File /r "win\PolyCite\*.*"
  IfFileExists "$INSTDIR\.stage-pc\runtime\pythonw.exe" +4
    SetOutPath "$INSTDIR"
    RMDir /r "$INSTDIR\.stage-pc"
    Abort
  CreateDirectory "$INSTDIR"
  SetOutPath "$INSTDIR"
  CreateDirectory "$INSTDIR\.previous-pc"
  ClearErrors
  IfFileExists "$INSTDIR\app\*.*" 0 +2
    Rename "$INSTDIR\app" "$INSTDIR\.previous-pc\app"
  IfErrors rollback
  IfFileExists "$INSTDIR\runtime\*.*" 0 +2
    Rename "$INSTDIR\runtime" "$INSTDIR\.previous-pc\runtime"
  IfErrors rollback
  IfFileExists "$INSTDIR\PolyCite.exe" 0 +2
    Rename "$INSTDIR\PolyCite.exe" "$INSTDIR\.previous-pc\PolyCite.exe"
  IfErrors rollback
  Rename "$INSTDIR\.stage-pc\runtime" "$INSTDIR\runtime"
  IfErrors rollback
  Rename "$INSTDIR\.stage-pc\app" "$INSTDIR\app"
  IfErrors undo_runtime
  Rename "$INSTDIR\.stage-pc\PolyCite.exe" "$INSTDIR\PolyCite.exe"
  IfErrors undo_app
  CopyFiles /SILENT "$INSTDIR\.stage-pc\polycite.ico" "$INSTDIR"
  CopyFiles /SILENT "$INSTDIR\.stage-pc\READ ME.txt" "$INSTDIR"
  RMDir /r "$INSTDIR\.previous-pc"
  RMDir /r "$INSTDIR\.stage-pc"
  Goto installed
  undo_app:
    RMDir /r "$INSTDIR\app"
  undo_runtime:
    RMDir /r "$INSTDIR\runtime"
  rollback:
    RMDir /r "$INSTDIR\.stage-pc"
    Rename "$INSTDIR\.previous-pc\app" "$INSTDIR\app"
    Rename "$INSTDIR\.previous-pc\runtime" "$INSTDIR\runtime"
    Rename "$INSTDIR\.previous-pc\PolyCite.exe" "$INSTDIR\PolyCite.exe"
    RMDir "$INSTDIR\.previous-pc"
    MessageBox MB_ICONSTOP "Files could not be replaced. Close PolyCite, check the installation folder and try again." /SD IDOK
    Abort
  installed:
  Delete "$DESKTOP\PolyCite Beta.lnk"
  Delete "$SMPROGRAMS\PolyCite Beta\PolyCite Beta.lnk"
  Delete "$SMPROGRAMS\PolyCite Beta\Uninstall PolyCite Beta.lnk"
  RMDir "$SMPROGRAMS\PolyCite Beta"
  CreateDirectory "$SMPROGRAMS\PolyCite"
  CreateShortCut "$SMPROGRAMS\PolyCite\PolyCite.lnk" "$INSTDIR\PolyCite.exe" "" "$INSTDIR\polycite.ico" 0 SW_SHOWNORMAL "" "PolyCite: references, PDFs and citations"
  CreateShortCut "$SMPROGRAMS\PolyCite\Uninstall PolyCite.lnk" "$INSTDIR\Uninstall PolyCite.exe" "" "$INSTDIR\polycite.ico" 0
  CreateShortCut "$DESKTOP\PolyCite.lnk" "$INSTDIR\PolyCite.exe" "" "$INSTDIR\polycite.ico" 0 SW_SHOWNORMAL "" "PolyCite: references, PDFs and citations"
  WriteRegStr HKCU "Software\Classes\PolyCite.Reference" "" "Reference file (PolyCite)"
  WriteRegStr HKCU "Software\Classes\PolyCite.Reference\DefaultIcon" "" "$INSTDIR\polycite.ico"
  WriteRegStr HKCU "Software\Classes\PolyCite.Reference\shell\open" "" "Import into PolyCite"
  WriteRegStr HKCU "Software\Classes\PolyCite.Reference\shell\open\command" "" '"$INSTDIR\PolyCite.exe" "%1"'
  WriteRegStr HKCU "Software\Classes\Applications\PolyCite.exe\shell\open\command" "" '"$INSTDIR\PolyCite.exe" "%1"'
  !insertmacro AssocExt ".ris"
  !insertmacro AssocExt ".enw"
  !insertmacro AssocExt ".bib"
  !insertmacro AssocExt ".nbib"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'

  WriteUninstaller "$INSTDIR\Uninstall PolyCite.exe"
  WriteRegStr HKCU "Software\PolyCite" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "PolyCite"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "1.0.0"
  WriteRegStr HKCU "${UNINSTKEY}" "Publisher" "Academic Consultant & Publisher"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\PolyCite.exe"
  WriteRegStr HKCU "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "URLInfoAbout" "https://www.acpublishers.com/polycite/"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall PolyCite.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  Call un.StopRunning
  Delete "$DESKTOP\PolyCite.lnk"
  Delete "$SMPROGRAMS\PolyCite\PolyCite.lnk"
  Delete "$SMPROGRAMS\PolyCite\Uninstall PolyCite.lnk"
  RMDir "$SMPROGRAMS\PolyCite"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\app"
  Delete "$INSTDIR\PolyCite.exe"
  Delete "$INSTDIR\PolyCite.lnk"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\READ ME.txt"
  Delete "$INSTDIR\polycite.ico"
  Delete "$INSTDIR\Uninstall PolyCite.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTKEY}"
  DeleteRegKey HKCU "Software\PolyCite"
  ; Word add-in: stop Word loading it, and do not start PolyCite at log-in any more
  DeleteRegValue HKCU "Software\Microsoft\Office\16.0\WEF\Developer" "6f3b7d2e-91c4-4f6a-a8d5-3e2c71b0f9a4"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "PolyCite"
  !insertmacro UnAssocExt ".ris"
  !insertmacro UnAssocExt ".enw"
  !insertmacro UnAssocExt ".bib"
  !insertmacro UnAssocExt ".nbib"
  DeleteRegKey HKCU "Software\Classes\PolyCite.Reference"
  DeleteRegKey HKCU "Software\Classes\Applications\PolyCite.exe"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
