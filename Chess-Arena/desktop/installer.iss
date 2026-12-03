[Setup]
AppId=ChessArena.Educational
AppName=Chess Arena
AppVersion=1.0
DefaultDirName={localappdata}\Programs\Chess Arena
PrivilegesRequired=lowest
OutputBaseFilename=ChessArenaSetup
OutputDir=..\dist
SetupIconFile=assets\app_icon.ico
UninstallDisplayIcon={app}\ChessArena.exe
Compression=lzma2
SolidCompression=yes

[Files]
Source: "..\dist\ChessArena.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Chess Arena"; Filename: "{app}\ChessArena.exe"

[Run]
Filename: "{app}\ChessArena.exe"; Description: "Launch Chess Arena"; Flags: postinstall nowait skipifsilent
