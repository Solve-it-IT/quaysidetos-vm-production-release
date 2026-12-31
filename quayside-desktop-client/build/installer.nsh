; Quayside TOS merged installer customisation (electron-builder NSIS).
; Assisted installer already asks: install folder
; (allowToChangeInstallationDirectory), per-user vs all-users
; (allowElevation), shortcuts, run after finish.
; This adds a role page (Office / Weighbridge / Gate-Camera) and
; Windows Firewall rules for the built-in Device Bridge.
; Role is written to role.txt beside the exe; the app reads it on
; first run and pre-selects the setup wizard. The wizard remains
; the place for server/scale/camera details (editable any time).

!include "nsDialogs.nsh"
!include "LogicLib.nsh"

Var QuaysideRole
Var RoleOfficeRadio
Var RoleWeighRadio
Var RoleGateRadio

!macro customPageAfterChangeDir
  Page custom QuaysideRolePageCreate QuaysideRolePageLeave
!macroend

Function QuaysideRolePageCreate
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  ${NSD_CreateLabel} 0 0 100% 28u "This PC will be used for (Device Bridge is built into the app - no separate install, no Python):"
  Pop $1
  ${NSD_CreateRadioButton} 0 34u 100% 14u "Weighbridge - scale + camera + printer (Device Bridge on)"
  Pop $RoleWeighRadio
  ${NSD_CreateRadioButton} 0 52u 100% 14u "Gate / Camera - IP camera, RFID, gate printer (Device Bridge on)"
  Pop $RoleGateRadio
  ${NSD_CreateRadioButton} 0 70u 100% 14u "Office - users and reports only (Device Bridge off)"
  Pop $RoleOfficeRadio
  ${NSD_Check} $RoleWeighRadio
  StrCpy $QuaysideRole "weighbridge"
  nsDialogs::Show
FunctionEnd

Function QuaysideRolePageLeave
  ${NSD_GetState} $RoleOfficeRadio $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $QuaysideRole "office"
  ${EndIf}
  ${NSD_GetState} $RoleGateRadio $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $QuaysideRole "gate-camera"
  ${EndIf}
  ${NSD_GetState} $RoleWeighRadio $0
  ${If} $0 == ${BST_CHECKED}
    StrCpy $QuaysideRole "weighbridge"
  ${EndIf}
FunctionEnd

!macro customInstall
  ; Remember chosen role for first-run wizard pre-selection.
  FileOpen $0 "$INSTDIR\role.txt" w
  FileWrite $0 "$QuaysideRole"
  FileClose $0

  ; Firewall: allow Device Bridge scale listen (15131) + localhost
  ; API (8787) on Private networks. Needs admin; fail-soft so a
  ; per-user install without elevation still completes - Windows
  ; will prompt on first bridge listen instead.
  ${If} $QuaysideRole != "office"
    nsExec::ExecToLog 'netsh advfirewall firewall add rule name="Quayside Device Bridge Scale" dir=in action=allow protocol=TCP localport=15131 profile=private program="$INSTDIR\${PRODUCT_FILENAME}.exe"'
    Pop $0
    nsExec::ExecToLog 'netsh advfirewall firewall add rule name="Quayside Device Bridge API" dir=in action=allow protocol=TCP localport=8787 profile=private program="$INSTDIR\${PRODUCT_FILENAME}.exe"'
    Pop $0
  ${EndIf}
!macroend

!macro customUnInstall
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name="Quayside Device Bridge Scale"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name="Quayside Device Bridge API"'
  Pop $0
  Delete "$INSTDIR\role.txt"
!macroend
