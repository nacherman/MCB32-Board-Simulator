; ==========================================================================
; MCB32 Board Simulator - NSIS Installer Script
; Version: 1.0.0
; Author: Nils Achermann
; ==========================================================================

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "nsDialogs.nsh"
!include "WinMessages.nsh"
!include "WordFunc.nsh"

; ---------------------------------------------------------------------------
; General Configuration
; ---------------------------------------------------------------------------
!define PRODUCT_NAME "MCB32 Board Simulator"
!define PRODUCT_VERSION "1.0.0"
!define PRODUCT_PUBLISHER "Nils Achermann"
!define PRODUCT_EXE "MCB32Simulator.exe"
!define PRODUCT_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${PRODUCT_NAME}"
!define PRODUCT_DIR_REGKEY "Software\MCB32Simulator"

Name "${PRODUCT_NAME} ${PRODUCT_VERSION}"
OutFile "MCB32Simulator_Setup.exe"
InstallDir "$LOCALAPPDATA\MCB32 Board Simulator"
InstallDirRegKey HKCU "${PRODUCT_DIR_REGKEY}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64

; ---------------------------------------------------------------------------
; Version Information (embedded in Setup.exe)
; ---------------------------------------------------------------------------
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "${PRODUCT_NAME}"
VIAddVersionKey "CompanyName" "${PRODUCT_PUBLISHER}"
VIAddVersionKey "FileDescription" "${PRODUCT_NAME} Setup"
VIAddVersionKey "FileVersion" "${PRODUCT_VERSION}"
VIAddVersionKey "ProductVersion" "${PRODUCT_VERSION}"
VIAddVersionKey "LegalCopyright" "Copyright 2026 ${PRODUCT_PUBLISHER}"

; ---------------------------------------------------------------------------
; MUI Settings
; ---------------------------------------------------------------------------
!define MUI_ABORTWARNING
!define MUI_ICON "NA-Logo_SIM.ico"
!define MUI_UNICON "NA-Logo_SIM.ico"

; Welcome page
!define MUI_WELCOMEPAGE_TITLE "Welcome to ${PRODUCT_NAME} Setup"
!define MUI_WELCOMEPAGE_TEXT "This wizard will guide you through the installation of ${PRODUCT_NAME} ${PRODUCT_VERSION}.$\r$\n$\r$\nThe MCB32 Board Simulator emulates the STM32F107VC-based MCB32 development board, allowing you to build and test embedded C programs without physical hardware.$\r$\n$\r$\nClick Next to continue."

; Finish page
!define MUI_FINISHPAGE_RUN "$INSTDIR\${PRODUCT_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Launch ${PRODUCT_NAME}"

; ---------------------------------------------------------------------------
; Variables
; ---------------------------------------------------------------------------
Var KeilPath
Var KeilPathDirRequest
Var KeilPathBrowseBtn
Var CreateDesktopShortcut
Var AddToPath

; ---------------------------------------------------------------------------
; Pages
; ---------------------------------------------------------------------------
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "LICENSE.txt"
Page custom KeilPathPage KeilPathPageLeave
!insertmacro MUI_PAGE_DIRECTORY
Page custom OptionsPage OptionsPageLeave
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; Uninstaller pages
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

; ---------------------------------------------------------------------------
; Language
; ---------------------------------------------------------------------------
!insertmacro MUI_LANGUAGE "English"

; ---------------------------------------------------------------------------
; Custom Page: Keil Installation Path
; ---------------------------------------------------------------------------
Function KeilPathPage
    !insertmacro MUI_HEADER_TEXT "Keil MDK-ARM Installation" "Select your Keil MDK-ARM installation directory."
    
    nsDialogs::Create 1018
    Pop $0

    ${NSD_CreateLabel} 0 0 100% 36u "Please select the directory where Keil MDK-ARM (uVision) is installed.$\r$\nThis is typically C:\Keil_v5 or C:\Program Files\Keil_v5.$\r$\nLeave empty to configure later in Settings."
    Pop $0

    ${NSD_CreateDirRequest} 0 44u 80% 12u "$KeilPath"
    Pop $KeilPathDirRequest

    ${NSD_CreateBrowseButton} 82% 43u 18% 14u "Browse..."
    Pop $KeilPathBrowseBtn
    ${NSD_OnClick} $KeilPathBrowseBtn KeilPathBrowse

    nsDialogs::Show
FunctionEnd

Function KeilPathBrowse
    nsDialogs::SelectFolderDialog "Select Keil Installation Directory" "C:\"
    Pop $0
    ${If} $0 != "error"
        ${NSD_SetText} $KeilPathDirRequest $0
    ${EndIf}
FunctionEnd

Function KeilPathPageLeave
    ${NSD_GetText} $KeilPathDirRequest $KeilPath
FunctionEnd

; ---------------------------------------------------------------------------
; Custom Page: Options (Desktop Shortcut + PATH)
; ---------------------------------------------------------------------------
Function OptionsPage
    !insertmacro MUI_HEADER_TEXT "Installation Options" "Choose additional options."
    
    nsDialogs::Create 1018
    Pop $0

    ${NSD_CreateCheckbox} 0 10u 100% 12u "Create Desktop Shortcut"
    Pop $CreateDesktopShortcut
    ${NSD_Check} $CreateDesktopShortcut

    ${NSD_CreateCheckbox} 0 30u 100% 12u "Add to System PATH (allows running from command line)"
    Pop $AddToPath
    ${NSD_Check} $AddToPath

    nsDialogs::Show
FunctionEnd

Function OptionsPageLeave
    ${NSD_GetState} $CreateDesktopShortcut $CreateDesktopShortcut
    ${NSD_GetState} $AddToPath $AddToPath
FunctionEnd

; ---------------------------------------------------------------------------
; Installer Section
; ---------------------------------------------------------------------------
Section "MainSection" SEC01
    SetOutPath "$INSTDIR"
    SetOverwrite on

    ; Copy all files from the PyInstaller build output directory
    ; dist folder is in the same directory as this .nsi file
    File "dist\MCB32Simulator\MCB32Simulator.exe"
    File /r "dist\MCB32Simulator\_internal"
    
    ; Copy documentation files
    File "LICENSE.txt"
    File /nonfatal "README.txt"

    ; --- Write Keil path into simulator_config.json ---
    ${If} $KeilPath != ""
        ; Escape backslashes for valid JSON (C:\Keil_v5 -> C:\\Keil_v5)
        ${WordReplace} $KeilPath "\" "\\" "+" $1
        FileOpen $0 "$INSTDIR\simulator_config.json" w
        FileWrite $0 '{$\r$\n'
        FileWrite $0 '  "color_scheme": "dark",$\r$\n'
        FileWrite $0 '  "board_rotation": 0,$\r$\n'
        FileWrite $0 '  "view_mode": "board",$\r$\n'
        FileWrite $0 '  "keil_path": "$1",$\r$\n'
        FileWrite $0 '  "theme": "dark",$\r$\n'
        FileWrite $0 '  "auto_save": true,$\r$\n'
        FileWrite $0 '  "show_welcome": true$\r$\n'
        FileWrite $0 '}$\r$\n'
        FileClose $0
    ${Else}
        ; Create default config if no Keil path provided
        FileOpen $0 "$INSTDIR\simulator_config.json" w
        FileWrite $0 '{$\r$\n'
        FileWrite $0 '  "color_scheme": "dark",$\r$\n'
        FileWrite $0 '  "board_rotation": 0,$\r$\n'
        FileWrite $0 '  "view_mode": "board",$\r$\n'
        FileWrite $0 '  "keil_path": "",$\r$\n'
        FileWrite $0 '  "theme": "dark",$\r$\n'
        FileWrite $0 '  "auto_save": true,$\r$\n'
        FileWrite $0 '  "show_welcome": true$\r$\n'
        FileWrite $0 '}$\r$\n'
        FileClose $0
    ${EndIf}

    ; --- Hide internal folders to prevent casual copying ---
    ; Hide the _internal folder and sensitive subfolders inside it
    SetFileAttributes "$INSTDIR\_internal" HIDDEN
    ${If} ${FileExists} "$INSTDIR\_internal\software\*.*"
        SetFileAttributes "$INSTDIR\_internal\software" HIDDEN
    ${EndIf}
    ${If} ${FileExists} "$INSTDIR\_internal\prebuilt\*.*"
        SetFileAttributes "$INSTDIR\_internal\prebuilt" HIDDEN
    ${EndIf}
    ${If} ${FileExists} "$INSTDIR\_internal\docs\*.*"
        SetFileAttributes "$INSTDIR\_internal\docs" HIDDEN
    ${EndIf}

    ; --- Start Menu shortcuts ---

    ; --- Start Menu shortcuts ---
    CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk" "$INSTDIR\${PRODUCT_EXE}" "" "$INSTDIR\${PRODUCT_EXE}" 0
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk" "$INSTDIR\uninstall.exe"

    ; --- Desktop shortcut (if selected) ---
    ${If} $CreateDesktopShortcut == ${BST_CHECKED}
        CreateShortCut "$DESKTOP\${PRODUCT_NAME}.lnk" "$INSTDIR\${PRODUCT_EXE}" "" "$INSTDIR\${PRODUCT_EXE}" 0
    ${EndIf}

    ; --- Add to User PATH (if selected) ---
    ${If} $AddToPath == ${BST_CHECKED}
        ReadRegStr $0 HKCU "Environment" "Path"
        ; Append to PATH
        WriteRegExpandStr HKCU "Environment" "Path" "$0;$INSTDIR"
        ; Notify Windows of environment change
        SendMessage ${HWND_BROADCAST} ${WM_WININICHANGE} 0 "STR:Environment" /TIMEOUT=5000
    ${EndIf}

    ; --- Write uninstaller ---
    WriteUninstaller "$INSTDIR\uninstall.exe"

    ; --- Registry entries for Add/Remove Programs ---
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "DisplayName" "${PRODUCT_NAME}"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "UninstallString" "$INSTDIR\uninstall.exe"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "DisplayIcon" "$INSTDIR\${PRODUCT_EXE}"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "DisplayVersion" "${PRODUCT_VERSION}"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "Publisher" "${PRODUCT_PUBLISHER}"
    WriteRegStr HKCU "${PRODUCT_UNINST_KEY}" "InstallLocation" "$INSTDIR"

    ; Calculate installed size
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKCU "${PRODUCT_UNINST_KEY}" "EstimatedSize" "$0"

    ; Save install dir to registry
    WriteRegStr HKCU "${PRODUCT_DIR_REGKEY}" "InstallDir" "$INSTDIR"

SectionEnd

; ---------------------------------------------------------------------------
; Uninstaller Section
; ---------------------------------------------------------------------------
Section "Uninstall"

    ; Remove from PATH if it was added
    ReadRegStr $0 HKCU "Environment" "Path"
    ${WordReplace} $0 ";$INSTDIR" "" "+" $0
    WriteRegExpandStr HKCU "Environment" "Path" "$0"
    SendMessage ${HWND_BROADCAST} ${WM_WININICHANGE} 0 "STR:Environment" /TIMEOUT=5000

    ; Remove shortcuts
    Delete "$DESKTOP\${PRODUCT_NAME}.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk"
    RMDir "$SMPROGRAMS\${PRODUCT_NAME}"

    ; Un-hide folders before deleting
    SetFileAttributes "$INSTDIR\_internal" NORMAL
    SetFileAttributes "$INSTDIR\_internal\software" NORMAL
    SetFileAttributes "$INSTDIR\_internal\prebuilt" NORMAL
    SetFileAttributes "$INSTDIR\_internal\docs" NORMAL

    ; Remove all installed files
    RMDir /r "$INSTDIR"

    ; Remove registry entries
    DeleteRegKey HKCU "${PRODUCT_UNINST_KEY}"
    DeleteRegKey HKCU "${PRODUCT_DIR_REGKEY}"

SectionEnd
