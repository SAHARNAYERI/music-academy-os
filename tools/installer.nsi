!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!ifndef REGKEY
!define REGKEY "MusicAcademyOS"
!endif
!ifndef MENUDIR
!define MENUDIR "Music Academy OS"
!endif
Unicode true
Name "Music Academy OS"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\${REGKEY}"
RequestExecutionLevel user
SetCompressor /SOLID zlib

VIProductVersion "1.13.0.0"
VIAddVersionKey "ProductName" "Music Academy OS"
VIAddVersionKey "ProductVersion" "1.13.0"
VIAddVersionKey "FileVersion" "1.13.0.0"
VIAddVersionKey "FileDescription" "Music Academy OS offline installer"
VIAddVersionKey "LegalCopyright" "See included third-party notices"
!define MUI_ABORTWARNING
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\MusicAcademyOS.exe"
!define MUI_FINISHPAGE_RUN_TEXT "$(LaunchText)"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "$(TaskbarText)"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION TaskbarOptions
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "French"
LangString LaunchText ${LANG_ENGLISH} "Launch Music Academy OS"
LangString LaunchText ${LANG_FRENCH} "Lancer Music Academy OS"
LangString TaskbarText ${LANG_ENGLISH} "Taskbar pinning guide"
LangString TaskbarText ${LANG_FRENCH} "Guide pour épingler à la barre des tâches"
LangString DesktopText ${LANG_ENGLISH} "Desktop shortcut"
LangString DesktopText ${LANG_FRENCH} "Raccourci sur le bureau"
LangString StartText ${LANG_ENGLISH} "Start menu shortcuts"
LangString StartText ${LANG_FRENCH} "Raccourcis du menu Démarrer"
LangString TaskbarHelp ${LANG_ENGLISH} "To pin the app: launch Music Academy OS, right-click its taskbar icon and choose 'Pin to taskbar'. Windows controls this confirmation."
LangString TaskbarHelp ${LANG_FRENCH} "Pour épingler l'application : lancez Music Academy OS, faites un clic droit sur son icône dans la barre des tâches et choisissez 'Épingler à la barre des tâches'. Windows gère cette confirmation."
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Windows x64 is required. / Windows x64 est requis."
    Abort
  ${EndIf}
FunctionEnd
Function .onVerifyInstDir
  ${If} $INSTDIR == "$WINDIR"
  ${OrIf} $INSTDIR == "$LOCALAPPDATA\MusicAcademyOS"
  ${OrIf} $INSTDIR == "$PROFILE"
  ${OrIf} $INSTDIR == "$PROGRAMFILES64"
    Abort
  ${EndIf}
FunctionEnd
Section "Music Academy OS (required)" Main
  SectionIn RO
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*.*"
  IfFileExists "$INSTDIR\ai\qwen2.5-1.5b-instruct-q4_k_m.gguf" 0 +2
  Delete "$INSTDIR\ai\qwen2.5-1.5b-instruct-q4_k_m.gguf"
  FileOpen $0 "$INSTDIR\academy-install.marker" w
  FileWrite $0 "MusicAcademyOS-1.2"
  FileClose $0
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "DisplayName" "Music Academy OS"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "DisplayVersion" "1.13.0"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "DisplayIcon" "$INSTDIR\MusicAcademyOS.exe"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "NoRepair" 1
SectionEnd
Section "$(DesktopText)" DesktopShortcut
  SetShellVarContext current
  CreateShortcut "$DESKTOP\${REGKEY}.lnk" "$INSTDIR\MusicAcademyOS.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}" "DesktopShortcut" "$DESKTOP\${REGKEY}.lnk"
SectionEnd
Section "$(StartText)" StartShortcuts
  CreateDirectory "$SMPROGRAMS\${MENUDIR}"
  CreateShortcut "$SMPROGRAMS\${MENUDIR}\Music Academy OS.lnk" "$INSTDIR\MusicAcademyOS.exe"
  CreateShortcut "$SMPROGRAMS\${MENUDIR}\Demo.lnk" "$INSTDIR\MusicAcademyOS.exe" "--demo"
  CreateShortcut "$SMPROGRAMS\${MENUDIR}\Uninstall.lnk" "$INSTDIR\Uninstall.exe"
SectionEnd
Function TaskbarOptions
  MessageBox MB_ICONINFORMATION "$(TaskbarHelp)"
FunctionEnd
Section "Uninstall"
  SetShellVarContext current
  IfFileExists "$INSTDIR\academy-install.marker" +3 0
    MessageBox MB_ICONSTOP "Installation marker missing; refusing removal."
    Abort
  Delete "$INSTDIR\MusicAcademyOS.exe"
  Delete "$INSTDIR\Open demo.cmd"
  Delete "$INSTDIR\START_HERE.txt"
  Delete "$INSTDIR\AI_BUNDLE.md"
  Delete "$INSTDIR\THIRD_PARTY_NOTICES.md"
  Delete "$INSTDIR\VALIDATION.md"
  Delete "$INSTDIR\RELEASE_NOTES.md"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\USER_GUIDE_FA.md"
  Delete "$INSTDIR\LICENSING.md"
  Delete "$INSTDIR\FINANCE_EXCHANGE.md"
  Delete "$INSTDIR\UPDATE_GUIDE_FA.md"
  Delete "$INSTDIR\RELEASE_MANIFEST.json"
  Delete "$INSTDIR\release-gift-validation.json"
  Delete "$INSTDIR\release-validation-v11.json"
  Delete "$INSTDIR\release-validation-v12.json"
  Delete "$INSTDIR\release-validation-v13.json"
  Delete "$INSTDIR\EXPERIENCE_GUIDE_FA.md"
  Delete "$INSTDIR\DAY_GUIDE_FA.md"
  Delete "$INSTDIR\release-validation-v14.json"
  Delete "$INSTDIR\release-validation-v15.json"
  Delete "$INSTDIR\release-validation-v16.json"
  Delete "$INSTDIR\COMMAND_DECK_GUIDE_FA.md"
  Delete "$INSTDIR\FOLLOWUP_GUIDE_FA.md"
  Delete "$INSTDIR\release-validation-v17.json"
  Delete "$INSTDIR\release-validation-v18.json"
  Delete "$INSTDIR\FOCUS_GUIDE_FA.md"
  Delete "$INSTDIR\release-validation-v19.json"
  Delete "$INSTDIR\release-validation-v20.json"
  Delete "$INSTDIR\CLASS_RECOVERY_GUIDE_FA.md"
  Delete "$INSTDIR\MANAGER_GUIDE_FA.md"
  Delete "$INSTDIR\MANAGER_GUIDE_EN.md"
  Delete "$INSTDIR\release-validation-v21.json"
  Delete "$INSTDIR\CONDUCTOR_GUIDE_FA.md"
  Delete "$INSTDIR\CONDUCTOR_GUIDE_EN.md"
  Delete "$INSTDIR\release-validation-v22.json"
  Delete "$INSTDIR\COPILOT_GUIDE_FA.md"
  Delete "$INSTDIR\COPILOT_GUIDE_EN.md"
  Delete "$INSTDIR\release-validation-v23.json"
  Delete "$INSTDIR\ANALYTICS_GUIDE_FA.md"
  Delete "$INSTDIR\CLOSURES_DESIGN_GUIDE_FA.md"
  Delete "$INSTDIR\FUTURE_GUIDE_FA.md"
  Delete "$INSTDIR\academy-install.marker"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\ai"
  RMDir /r "$INSTDIR\licenses"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\${REGKEY}.lnk"
  Delete "$SMPROGRAMS\${MENUDIR}\Music Academy OS.lnk"
  Delete "$SMPROGRAMS\${MENUDIR}\Demo.lnk"
  Delete "$SMPROGRAMS\${MENUDIR}\Uninstall.lnk"
  RMDir "$SMPROGRAMS\${MENUDIR}"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${REGKEY}"
SectionEnd

