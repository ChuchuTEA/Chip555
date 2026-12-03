; Instalador de Windows de Chip555 (Inno Setup 6). Lo arma el workflow "instalador" de GitHub Actions:
;   iscc /DVersion=0.2.0 instalador\chip555.iss      (necesita dist\chip555.exe ya construido con PyInstaller)
; Instala para el usuario (sin permisos de administrador), con accesos directos, desinstalador y, al final, la
; opción de agregar el botón "Revisar con Chip555" a KiCad.

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6C1F2E5A-5A55-4C55-9C55-C0DE00000555}
AppName=Chip555
AppVersion={#Version}
AppPublisher=Andes Industrias
AppPublisherURL=https://github.com/ChuchuTEA/Chip555
AppSupportURL=https://github.com/ChuchuTEA/Chip555/issues
DefaultDirName={localappdata}\Programs\Chip555
DefaultGroupName=Chip555
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Chip555-instalador-{#Version}
SetupIconFile=chip555.ico
UninstallDisplayIcon={app}\chip555.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\LICENSE
ShowLanguageDialog=auto

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\chip555.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "chip555.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Revisar una placa con Chip555"; Filename: "{app}\chip555.exe"; Parameters: "revisar"; IconFilename: "{app}\chip555.ico"
Name: "{group}\Agregar el botón a KiCad"; Filename: "{app}\chip555.exe"; Parameters: "plugin --pausa"; IconFilename: "{app}\chip555.ico"
Name: "{group}\Corregir mi librería de símbolos"; Filename: "{app}\chip555.exe"; Parameters: "arreglar --pausa"; IconFilename: "{app}\chip555.ico"
Name: "{group}\Desinstalar Chip555"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Chip555 - Revisar placa"; Filename: "{app}\chip555.exe"; Parameters: "revisar"; IconFilename: "{app}\chip555.ico"; Tasks: escritorio

[Run]
Filename: "{app}\chip555.exe"; Parameters: "plugin --pausa"; Description: "Agregar el botón ""Revisar con Chip555"" a KiCad"; Flags: postinstall nowait skipifsilent
Filename: "{app}\chip555.exe"; Parameters: "revisar"; Description: "Revisar una placa ahora"; Flags: postinstall nowait skipifsilent unchecked

[UninstallDelete]
; la copia de trabajo que despliega el .exe (código y packs); las cards que generaste quedan si las movés antes
Type: filesandordirs; Name: "{localappdata}\Chip555"
