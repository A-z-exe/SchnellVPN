; ============================================================================
;  SchnellVPN — NSIS installer (SchnellVPN-<version>-Setup.exe)
;
;  Build (from windows\nsis, with windows\dist\SchnellVPN.exe already built):
;    makensis /INPUTCHARSET UTF8 /DAPP_VERSION=1.7.27 installer.nsi
;
;  Output: windows\dist\SchnellVPN-<version>-Setup.exe
;
;  Per-user install into %LOCALAPPDATA%\Programs\SchnellVPN so the built-in
;  in-app updater can replace the exe without administrator rights.
; ============================================================================

!include "MUI2.nsh"

!ifndef APP_VERSION
  !define APP_VERSION "1.7.27"
!endif
!ifndef APP_NAME
  !define APP_NAME "SchnellVPN"
!endif
!define APP_PUBLISHER "A-z-exe"
!define APP_EXE "SchnellVPN.exe"
!define FILES_DIR "..\dist"
!define REG_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SchnellVPN"

Unicode true
Name "${APP_NAME} ${APP_VERSION}"
OutFile "..\dist\${APP_NAME}-${APP_VERSION}-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\${APP_NAME}"
InstallDirRegKey HKCU "${REG_KEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma

!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "$(RunAfterInstall)"
!define MUI_ICON "..\resources\schnellvpn.ico"
!define MUI_UNICON "..\resources\schnellvpn.ico"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Farsi"

LangString RunAfterInstall ${LANG_ENGLISH} "Launch SchnellVPN"
LangString RunAfterInstall ${LANG_FARSI} "اجرای SchnellVPN"

Function .onInit
  !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd

Section "Install"
  ; Close a running copy so the executable can be replaced. taskkill exits
  ; harmlessly (128) when the app is not running.
  nsExec::ExecToLog 'taskkill /IM ${APP_EXE} /F'
  Sleep 1500

  SetOutPath "$INSTDIR"
  File "${FILES_DIR}\${APP_EXE}"

  ; Start Menu
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe"

  ; Desktop shortcut
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"

  ; Uninstaller
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  ; Add/Remove Programs entries (current user)
  WriteRegStr HKCU "${REG_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${REG_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${REG_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${REG_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${REG_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REG_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REG_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${REG_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REG_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  nsExec::ExecToLog 'taskkill /IM ${APP_EXE} /F'
  Sleep 1500

  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\Uninstall ${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"

  DeleteRegKey HKCU "${REG_KEY}"

  ; Remove the app folder; user data lives in %APPDATA% and %LOCALAPPDATA%.
  RMDir /r "$INSTDIR"
SectionEnd
