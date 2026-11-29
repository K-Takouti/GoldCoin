#ifndef AppVersion
  #error AppVersion must be provided by scripts/build_windows.py
#endif
#ifndef NumericVersion
  #error NumericVersion must be provided by scripts/build_windows.py
#endif
#ifndef BundleDir
  #error BundleDir must be provided by scripts/build_windows.py
#endif
#ifndef OutputDir
  #error OutputDir must be provided by scripts/build_windows.py
#endif

[Setup]
AppId=GoldCoin.Desktop
AppName=GoldCoin
AppVersion={#AppVersion}
VersionInfoVersion={#NumericVersion}
DefaultDirName={localappdata}\Programs\GoldCoin
DefaultGroupName=GoldCoin
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
OutputDir={#OutputDir}
OutputBaseFilename=GoldCoin-{#AppVersion}-windows-x64-setup
UninstallDisplayIcon={app}\GoldCoin.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=GoldCoin.Desktop
SetupMutex=GoldCoin.Desktop.Setup
CloseApplications=no
RestartApplications=no
AppPublisherURL=https://github.com/K-Takouti/GoldCoin
AppUpdatesURL=https://github.com/K-Takouti/GoldCoin/releases

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\GoldCoin"; Filename: "{app}\GoldCoin.exe"

[Run]
Filename: "{app}\GoldCoin.exe"; Description: "Open GoldCoin"; Flags: nowait postinstall skipifsilent
