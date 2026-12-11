#define AppVersion "1.1.1"
#ifndef PublishDir
#define PublishDir "..\bin\Release\net8.0-windows10.0.19041.0\win-x64\publish"
#endif
[Setup]
AppId={{E7898A70-1C32-48D1-81C1-0559AC291720}
AppName=PSUM Check - Business Edition
AppVersion={#AppVersion}
AppPublisher=KyotoBlazeDev
AppPublisherURL=https://github.com/KyotoBlazeDev
LicenseFile=..\license.txt
VersionInfoCompany=KyotoBlazeDev
VersionInfoDescription=PSUM Check - Business Edition Setup
VersionInfoProductName=PSUM Check - Business Edition
VersionInfoVersion={#AppVersion}
VersionInfoProductVersion={#AppVersion}
SetupIconFile=..\Assets\battery_paper_app_icon.ico
DefaultDirName={autopf}\PSUM\Business Edition
DefaultGroupName=PSUM Check - Business Edition
PrivilegesRequired=admin
MinVersion=10.0.19041
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\artifacts
OutputBaseFilename=PSUM-Business-Setup-{#AppVersion}-x64
UninstallDisplayIcon={app}\PSUM Check - Business Edition.exe
CloseApplications=yes
RestartApplications=no
SetupLogging=yes
UninstallLogging=yes
Compression=lzma2
SolidCompression=yes
[Files]
Source: "{#PublishDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{autoprograms}\PSUM Check - Business Edition"; Filename: "{app}\PSUM Check - Business Edition.exe"
[Registry]
Root: HKLM; Subkey: "Software\PSUM\BusinessEdition"; ValueType: string; ValueName: "Version"; ValueData: "{#AppVersion}"; Flags: uninsdeletekey
Root: HKLM; Subkey: "Software\PSUM\BusinessEdition"; ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"

