; fanyi-app NSIS 安装脚本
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
!define APP_NAME "fanyi-app"
!define APP_EXE "fanyi.exe"
!define PUBLISHER "fanyi-app"
!define URL_INFO "https://github.com/caojiafeng76/shiyu"

Name "${APP_NAME} v${VERSION}"
OutFile "${BUILD_DIR}\fanyi_setup_${VERSION}.exe"
InstallDir "$PROGRAMFILES64\${APP_NAME}"
InstallDirRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" "InstallLocation"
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
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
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
Function .onInit
  ; 检测运行中的 fanyi-app 进程
  nsExec::ExecToStack 'tasklist /FI "IMAGENAME eq ${APP_EXE}" /NH'
  Pop $0
  Pop $1
  StrCpy $2 $1 9
  ${If} $2 == "${APP_EXE}"
    ${If} ${Silent}
      Abort
    ${EndIf}
    MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION \
      "检测到 ${APP_NAME} 正在运行。$\n请先退出程序后再继续安装。" \
      IDOK +2
    Abort
  ${EndIf}
FunctionEnd

; ---------------------------------------------------------------------------
; 安装选项页（静默安装时自动跳过，两个选项均为关）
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
  nsDialogs::Show
FunctionEnd

Function PageInstallOptionsLeave
  ${NSD_GetState} $cbDesktop $0
  StrCpy $cbDesktop $0
  ${NSD_GetState} $cbAutoStart $0
  StrCpy $cbAutoStart $0
FunctionEnd

; ---------------------------------------------------------------------------
; 主安装段
; ---------------------------------------------------------------------------
Section "${APP_NAME} (必需)" SecMain
  SectionIn RO
  SetShellVarContext all
  SetOutPath "$INSTDIR"

  ; 主程序
  File "/oname=${APP_EXE}" "${BUILD_DIR}\${APP_EXE}"

  ; 配置模板（始终更新）
  File "/oname=config.example.json" "..\config.example.json"

  ; 首次安装时生成 config.json，已有则绝不覆盖
  SetOverwrite off
  File "/oname=config.json" "..\config.example.json"
  SetOverwrite on

  ; 卸载程序
  WriteUninstaller "$INSTDIR\uninstall.exe"

  ; 开始菜单
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" \
    "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" \
    "$INSTDIR\uninstall.exe"

  ; 可选: 桌面快捷方式
  ${If} $cbDesktop == 1
    CreateShortCut "$DESKTOP\${APP_NAME}.lnk" \
      "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  ${EndIf}

  ; 可选: 开机自启（键名与 core/autostart.py 保持一致）
  ${If} $cbAutoStart == 1
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Run" \
      "${APP_NAME}" '"$INSTDIR\${APP_EXE}"'
  ${EndIf}

  ; Add/Remove Programs 条目
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "URLInfoAbout" "${URL_INFO}"
  WriteRegDWORD HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "NoModify" 1
  WriteRegDWORD HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM \
    "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}" \
    "EstimatedSize" $0
SectionEnd

; ---------------------------------------------------------------------------
; 卸载段
; ---------------------------------------------------------------------------
Section "Uninstall"
  SetShellVarContext all

  ; 清除自启（无论安装时是否勾选）
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "${APP_NAME}"

  ; 结束运行中的进程
  nsExec::ExecToLog 'taskkill /IM ${APP_EXE} /F /T'
  Sleep 500

  ; 删除程序文件
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\config.example.json"

  ; 询问是否删除用户配置（含 API Key）；静默卸载时保留
  ${IfNot} ${Silent}
    MessageBox MB_YESNO|MB_ICONQUESTION \
      "是否同时删除安装目录和当前用户的配置文件 config.json（含 API Key）？" \
      IDNO keep_config
    Delete "$INSTDIR\config.json"
    SetShellVarContext current
    Delete "$LOCALAPPDATA\${APP_NAME}\config.json"
    RMDir "$LOCALAPPDATA\${APP_NAME}"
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
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_NAME}"

  SetAutoClose true
SectionEnd
