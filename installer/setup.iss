#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8E34F2B1-9C22-4D58-8A41-3579BDF02468}
AppName=Geophys
AppVersion={#AppVersion}
AppPublisher=Benchline Software
AppPublisherURL=https://benchlinelabs.github.io/
DefaultDirName={localappdata}\Programs\Geophys
DefaultGroupName=Geophys
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Geophys-Setup-{#AppVersion}
SetupIconFile=..\geophys\static\assets\geophys_app.ico
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el Escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\Geophys\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Geophys"; Filename: "{app}\Geophys.exe"; IconFilename: "{app}\Geophys.exe"
Name: "{autodesktop}\Geophys"; Filename: "{app}\Geophys.exe"; IconFilename: "{app}\Geophys.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Geophys.exe"; Description: "Ejecutar Geophys v{#AppVersion}"; Flags: nowait postinstall skipifsilent
