; 拾语 Shiyu NSIS 安装脚本
; 用法: makensis /DVERSION=1.0.0 /DBUILD_DIR=..\dist installer\installer.nsi
; 注意: 本文件必须保存为 UTF-8 带 BOM，否则中文界面乱码

Unicode True
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "nsDialogs.nsh"

; ---------------------------------------------------------------------------
; 编译时常量（/D 参数覆盖默认值）
; ---------------------------------------------------------------------------
!ifndef VERSION
  !define VERSION "0.0.0"
!endif
!ifndef BUILD_DIR
  !define BUILD_DIR "..\dist"
!endif

; ---------------------------------------------------------------------------
; 基本信息
; ---------------------------------------------------------------------------
!define APP_NAME "拾语 Shiyu"
!define APP_KEY "Shiyu"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\fanyi-app"
!define RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"
!define APP_EXE "shiyu.exe"
!define PUBLISHER "Shiyu"
!define URL_INFO "https://github.com/caojiafeng76/shiyu"

Name "${APP_NAME} v${VERSION}"
OutFile "${BUILD_DIR}\shiyu_setup_${VERSION}.exe"
InstallDir "$PROGRAMFILES64\Shiyu"
InstallDirRegKey HKLM "${UNINSTALL_KEY}" "InstallLocation"
RequestExecutionLevel admin
SetCompressor /SOLID lzma

; 安装程序自身的版本资源
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "FileDescription" "${APP_NAME} 安装程序"
VIAddVersionKey "FileVersion" "${VERSION}.0"
VIAddVersionKey "ProductVersion" "${VERSION}.0"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "LegalCopyright" ""

; ---------------------------------------------------------------------------
; 现代 UI 配置
; ---------------------------------------------------------------------------
!define MUI_ICON "..\assets\icon.ico"
!define MUI_UNICON "..\assets\icon.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchShiyu
!define MUI_FINISHPAGE_RUN_TEXT "运行 ${APP_NAME}"

; ---------------------------------------------------------------------------
; 安装页面
; ---------------------------------------------------------------------------
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
Page custom PageInstallOptions PageInstallOptionsLeave
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

; ---------------------------------------------------------------------------
; 卸载页面
; ---------------------------------------------------------------------------
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

; ---------------------------------------------------------------------------
; 语言（必须在所有页面宏之后）
; ---------------------------------------------------------------------------
!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; ---------------------------------------------------------------------------
; 安装前检查: 提示关闭运行中的实例
; ---------------------------------------------------------------------------
; 从桌面 Shell 启动，避免直接继承安装器的管理员权限。
Function LaunchShiyu
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\${APP_EXE}"'
FunctionEnd

Var desktopEnabled
Var autoEnabled
Var previousDir

!macro CheckRunning
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "Global\fanyi-app-single-instance-mutex") p.r0'
  ${If} $0 != 0
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_OK|MB_ICONEXCLAMATION "请先退出正在运行的拾语或旧版 Fanyi，再继续。" /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
!macroend

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "需要 64 位 Windows。" /SD IDOK
    Abort
  ${EndIf}
  ReadRegStr $previousDir HKLM "${UNINSTALL_KEY}" "InstallLocation"
  SetShellVarContext all
  IfFileExists "$DESKTOP\fanyi-app.lnk" 0 +2
    StrCpy $desktopEnabled 1
  IfFileExists "$DESKTOP\${APP_NAME}.lnk" 0 +2
    StrCpy $desktopEnabled 1
  ReadRegStr $0 HKCU "${RUN_KEY}" "fanyi-app"
  ReadRegStr $1 HKCU "${RUN_KEY}" "${APP_KEY}"
  ${If} $0 != ""
  ${OrIf} $1 != ""
    StrCpy $autoEnabled 1
  ${EndIf}
  !insertmacro CheckRunning
FunctionEnd

; ---------------------------------------------------------------------------
; 安装选项页（静默升级时继承原有选项）
; ---------------------------------------------------------------------------
Var cbDesktop
Var cbAutoStart

Function PageInstallOptions
  ${If} ${Silent}
    StrCpy $cbDesktop 0
    StrCpy $cbAutoStart 0
    Abort
  ${EndIf}
  nsDialogs::Create 1018
  Pop $0
  ${NSD_CreateLabel} 0 0 100% 12u "安装选项:"
  Pop $0
  ${NSD_CreateCheckBox} 0 16u 100% 12u "创建桌面快捷方式"
  Pop $cbDesktop
  ${NSD_CreateCheckBox} 0 32u 100% 12u "开机自动启动 ${APP_NAME}"
  Pop $cbAutoStart
  ${If} $desktopEnabled == 1
    ${NSD_Check} $cbDesktop
  ${EndIf}
  ${If} $autoEnabled == 1
    ${NSD_Check} $cbAutoStart
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function PageInstallOptionsLeave
  ${NSD_GetState} $cbDesktop $0
  StrCpy $desktopEnabled $0
  ${NSD_GetState} $cbAutoStart $0
  StrCpy $autoEnabled $0
FunctionEnd

; ---------------------------------------------------------------------------
; 主安装段
; ---------------------------------------------------------------------------
Section "${APP_NAME} (必需)" SecMain
  SectionIn RO
  SetShellVarContext all
  SetOutPath "$INSTDIR"

  !insertmacro CheckRunning
  ; 上次在提交前中断的升级，仅恢复本安装器创建的备份。
  StrCpy $9 "$INSTDIR\.shiyu-upgrade"
  IfFileExists "$9\pending" restore stage
  restore:
    ClearErrors
    IfFileExists "$9\shiyu.exe.bak" 0 +3
      Delete "$INSTDIR\shiyu.exe"
      Rename "$9\shiyu.exe.bak" "$INSTDIR\shiyu.exe"
    IfFileExists "$9\uninstall.exe.bak" 0 +3
      Delete "$INSTDIR\uninstall.exe"
      Rename "$9\uninstall.exe.bak" "$INSTDIR\uninstall.exe"
    IfErrors failed
    Delete "$9\pending"
  stage:
    CreateDirectory "$9"
    ClearErrors
    SetOverwrite on
    File "/oname=.shiyu-upgrade\shiyu.exe" "${BUILD_DIR}\shiyu.exe"
    WriteUninstaller "$9\uninstall.exe"
    GetDLLVersion "$9\shiyu.exe" $0 $1
    IfErrors failed
    !getdllversion /Packed "${BUILD_DIR}\shiyu.exe" expected_
    IntCmp $0 ${expected_HIGH} 0 failed failed
    IntCmp $1 ${expected_LOW} 0 failed failed
    File "/oname=config.example.json" "..\config.example.json"
    File "..\assets\NOTICE.txt"
    File "..\assets\Apache-2.0.txt"
    IfFileExists "$INSTDIR\config.json" +2 0
      File "/oname=config.json" "..\config.example.json"
    IfErrors failed
    Delete "$9\shiyu.exe.bak"
    Delete "$9\uninstall.exe.bak"
    ClearErrors
    FileOpen $0 "$9\pending" w
    IfErrors failed
    FileClose $0
    IfFileExists "$INSTDIR\shiyu.exe" 0 +2
      Rename "$INSTDIR\shiyu.exe" "$9\shiyu.exe.bak"
    IfErrors rollback
    IfFileExists "$INSTDIR\uninstall.exe" 0 +2
      Rename "$INSTDIR\uninstall.exe" "$9\uninstall.exe.bak"
    IfErrors rollback
    Rename "$9\shiyu.exe" "$INSTDIR\shiyu.exe"
    IfErrors rollback
    Rename "$9\uninstall.exe" "$INSTDIR\uninstall.exe"
    IfErrors rollback
    Delete "$9\pending"
    Delete "$9\shiyu.exe.bak"
    Delete "$9\uninstall.exe.bak"
    RMDir "$9"
    Goto committed
  rollback:
    IfFileExists "$9\shiyu.exe" +2 0
      Delete "$INSTDIR\shiyu.exe"
    IfFileExists "$9\shiyu.exe.bak" 0 +2
      Rename "$9\shiyu.exe.bak" "$INSTDIR\shiyu.exe"
    IfFileExists "$9\uninstall.exe.bak" 0 +2
      Rename "$9\uninstall.exe.bak" "$INSTDIR\uninstall.exe"
  failed:
    SetErrorLevel 3
    Abort "无法更新程序文件。请检查空间和文件占用后重新安装。"
  committed:
  ; 仅替换登记过的旧程序，不动配置和其他文件。
  ${If} $previousDir != ""
  ${AndIf} $previousDir == $INSTDIR
    Delete "$INSTDIR\fanyi.exe"
  ${EndIf}
  Delete "$DESKTOP\fanyi-app.lnk"
  Delete "$SMPROGRAMS\fanyi-app\fanyi-app.lnk"
  Delete "$SMPROGRAMS\fanyi-app\卸载 fanyi-app.lnk"
  RMDir "$SMPROGRAMS\fanyi-app"
  DeleteRegValue HKCU "${RUN_KEY}" "fanyi-app"

  ; 开始菜单
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" \
    "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" \
    "$INSTDIR\uninstall.exe"

  ; 可选: 桌面快捷方式
  ${If} $desktopEnabled == 1
    CreateShortCut "$DESKTOP\${APP_NAME}.lnk" \
      "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  ${Else}
    Delete "$DESKTOP\${APP_NAME}.lnk"
  ${EndIf}

  ; 可选: 开机自启（键名与 core/autostart.py 保持一致）
  ${If} $autoEnabled == 1
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" \
      "${APP_KEY}" '"$INSTDIR\${APP_EXE}"'
  ${Else}
    DeleteRegValue HKCU "${RUN_KEY}" "${APP_KEY}"
  ${EndIf}

  ; Add/Remove Programs 条目
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM \
    "${UNINSTALL_KEY}" \
    "URLInfoAbout" "${URL_INFO}"
  WriteRegDWORD HKLM \
    "${UNINSTALL_KEY}" \
    "NoModify" 1
  WriteRegDWORD HKLM \
    "${UNINSTALL_KEY}" \
    "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM \
    "${UNINSTALL_KEY}" \
    "EstimatedSize" $0
SectionEnd

; ---------------------------------------------------------------------------
; 卸载段
; ---------------------------------------------------------------------------
Section "Uninstall"
  SetShellVarContext all

  !insertmacro CheckRunning
  ; 清除自启（无论安装时是否勾选）
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${APP_KEY}"


  Delete "$INSTDIR\NOTICE.txt"
  Delete "$INSTDIR\Apache-2.0.txt"
  ; 删除程序文件
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\config.example.json"

  ; 询问是否删除用户配置（含 API Key）；静默卸载时保留
  ${IfNot} ${Silent}
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 \
      "是否同时删除安装目录和当前用户的配置文件 config.json（含 API Key）？" \
      IDNO keep_config
    Delete "$INSTDIR\config.json"
    SetShellVarContext current
    Delete "$LOCALAPPDATA\fanyi-app\config.json"
    RMDir "$LOCALAPPDATA\fanyi-app"
    SetShellVarContext all
    keep_config:
  ${EndIf}

  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"

  ; 删除快捷方式
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"

  ; 删除 Add/Remove Programs
  DeleteRegKey HKLM "${UNINSTALL_KEY}"

  SetAutoClose true
SectionEnd
