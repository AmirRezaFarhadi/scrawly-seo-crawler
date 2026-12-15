; Inno Setup script for Scrawly Personal (WS11)
; Build with:  iscc packaging\windows\Scrawly.iss
; Optional: place WebView2RuntimeInstaller.exe next to the built app to install
; the runtime silently during setup (the app also offers it on first launch).

#define MyAppName "Scrawly Personal"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Amir Reza Farhadi"
#define MyAppURL "https://github.com/AmirRezaFarhadi/scrawly-seo-crawler"
#define MyAppExeName "Scrawly.exe"
#define MyBuildDir "..\\..\\dist\\Scrawly"
#define MyOutputDir "..\\..\\dist\\installer"

[Setup]
AppId={{B8F4B5D2-5F6A-4E9C-9D2A-F0C9D7B6A111}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\Scrawly
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
OutputDir={#MyOutputDir}
OutputBaseFilename=Scrawly-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
SetupLogging=yes
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#MyBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#MyBuildDir}\WebView2RuntimeInstaller.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\WebView2RuntimeInstaller.exe"; Parameters: "/silent /install"; \
  Flags: waituntilterminated skipifdoesntexist; Check: NeedsWebView2
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; \
  Flags: nowait postinstall skipifsilent

[Code]
function NeedsWebView2(): Boolean;
var
  Value: string;
begin
  Result := False;
  if RegQueryStringValue(HKEY_LOCAL_MACHINE,
    'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Value) then
    Result := Value <> '';
  if (not Result) and RegQueryStringValue(HKEY_LOCAL_MACHINE,
    'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Value) then
    Result := Value <> '';
  if (not Result) and RegQueryStringValue(HKEY_CURRENT_USER,
    'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
    'pv', Value) then
    Result := Value <> '';
end;
