; Instalador de Windows de Chip555 (Inno Setup 6). Lo arma el workflow "instalador" de GitHub Actions:
;   iscc /DVersion=0.2.0 instalador\chip555.iss      (necesita dist\chip555.exe ya construido con PyInstaller)
;
; Pensado para alguien que nunca vio el proyecto: tres pantallas y ninguna pregunta que no sepa contestar.
;   1. "Instalar Chip555": qué hace en una línea, dos casillas ya tildadas (botón en KiCad, acceso directo), Instalar.
;   2. Barra de progreso (copia el .exe y agrega el botón a KiCad, sin abrir consolas).
;   3. "Listo": dónde está el botón y una casilla "Revisar una placa ahora".
; Sin carpeta de destino, sin licencia para aceptar (MIT no lo pide; queda en la carpeta), sin pantalla de
; resumen, sin permisos de administrador. Idioma: el de Windows (español o inglés), sin preguntar.

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6C1F2E5A-5A55-4C55-9C55-C0DE00000555}
AppName=Chip555
AppVersion={#Version}
AppPublisher=Tomás Arancibia
AppPublisherURL=https://github.com/ChuchuTEA/Chip555
AppSupportURL=https://github.com/ChuchuTEA/Chip555/issues
DefaultDirName={localappdata}\Programs\Chip555
DefaultGroupName=Chip555
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Chip555-instalador-{#Version}
SetupIconFile=chip555.ico
UninstallDisplayIcon={app}\chip555.exe
UninstallDisplayName=Chip555
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardSizePercent=100
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
; Pantalla 1: la de tareas hace de bienvenida (título, una línea de qué es, casillas, botón "Instalar")
es.WizardSelectTasks=Instalar Chip555
es.SelectTasksDesc=Revisa tu placa de KiCad antes de mandarla a fabricar.
es.SelectTasksLabel2=Chip555 busca errores de conexión (diodos al revés, pines sin conectar, tensiones de más) y te dice cuáles son y por qué.%n%nYa está todo elegido. Tocá Instalar.
en.WizardSelectTasks=Install Chip555
en.SelectTasksDesc=Checks your KiCad board before you send it to the fab.
en.SelectTasksLabel2=Chip555 looks for wiring mistakes (reversed diodes, unconnected pins, over-voltage) and tells you which ones and why.%n%nEverything is already selected. Click Install.
; Pantalla 3
es.FinishedHeadingLabel=Listo
es.FinishedLabelNoIcons=Para revisar una placa, abrí el editor de placas de KiCad y tocá el botón de Chip555 (el chip con un punto naranja, arriba a la derecha).%n%nSi KiCad estaba abierto, cerralo y abrilo de nuevo para que aparezca.
es.FinishedLabel=Para revisar una placa, abrí el editor de placas de KiCad y tocá el botón de Chip555 (el chip con un punto naranja, arriba a la derecha). También podés usar "Chip555 - Revisar placa" en el escritorio.%n%nSi KiCad estaba abierto, cerralo y abrilo de nuevo para que aparezca.
en.FinishedHeadingLabel=Done
en.FinishedLabelNoIcons=To check a board, open the KiCad PCB editor and click the Chip555 button (the chip with an orange dot, top right).%n%nIf KiCad was open, close it and open it again so the button shows up.
en.FinishedLabel=To check a board, open the KiCad PCB editor and click the Chip555 button (the chip with an orange dot, top right). You can also use "Chip555 - Check board" on your desktop.%n%nIf KiCad was open, close it and open it again so the button shows up.

[CustomMessages]
es.TareaKiCad=Agregar el botón "Revisar con Chip555" a KiCad
en.TareaKiCad=Add the "Check with Chip555" button to KiCad
es.TareaEscritorio=Crear un acceso directo en el escritorio
en.TareaEscritorio=Create a desktop shortcut
es.AgregandoBoton=Agregando el botón a KiCad...
en.AgregandoBoton=Adding the button to KiCad...
es.RevisarAhora=Revisar una placa ahora
en.RevisarAhora=Check a board now
es.SinKiCad=%n%nNo encontramos KiCad en esta PC. Chip555 funciona igual (elegís el archivo de la placa), pero para tener el botón instalá KiCad desde kicad.org y después usá "Agregar el botón a KiCad" en el menú Inicio.
en.SinKiCad=%n%nKiCad was not found on this PC. Chip555 still works (you pick the board file), but to get the button install KiCad from kicad.org and then use "Add the button to KiCad" in the Start menu.
es.KiCadSinAbrir=%n%nKiCad está instalado pero nunca se abrió. Abrilo una vez y después usá "Agregar el botón a KiCad" en el menú Inicio.
en.KiCadSinAbrir=%n%nKiCad is installed but has never been opened. Open it once, then use "Add the button to KiCad" in the Start menu.
es.MenuRevisar=Revisar una placa con Chip555
en.MenuRevisar=Check a board with Chip555
es.MenuBoton=Agregar el botón a KiCad
en.MenuBoton=Add the button to KiCad
es.MenuArreglar=Corregir mi librería de símbolos
en.MenuArreglar=Fix my symbol library
es.Escritorio=Chip555 - Revisar placa
en.Escritorio=Chip555 - Check board

[Tasks]
Name: "kicad"; Description: "{cm:TareaKiCad}"; Check: KiCadListo
Name: "escritorio"; Description: "{cm:TareaEscritorio}"

[Files]
Source: "..\dist\chip555.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "chip555.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\{cm:MenuRevisar}"; Filename: "{app}\chip555.exe"; Parameters: "revisar"; IconFilename: "{app}\chip555.ico"
Name: "{group}\{cm:MenuBoton}"; Filename: "{app}\chip555.exe"; Parameters: "plugin --pausa"; IconFilename: "{app}\chip555.ico"
Name: "{group}\{cm:MenuArreglar}"; Filename: "{app}\chip555.exe"; Parameters: "arreglar --pausa"; IconFilename: "{app}\chip555.ico"
Name: "{group}\{cm:UninstallProgram,Chip555}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{cm:Escritorio}"; Filename: "{app}\chip555.exe"; Parameters: "revisar"; IconFilename: "{app}\chip555.ico"; Tasks: escritorio

[Run]
; durante la instalación, sin ventana: el usuario solo ve la barra de progreso
Filename: "{app}\chip555.exe"; Parameters: "plugin"; StatusMsg: "{cm:AgregandoBoton}"; Flags: runhidden waituntilterminated; Tasks: kicad
; pantalla final
Filename: "{app}\chip555.exe"; Parameters: "revisar"; Description: "{cm:RevisarAhora}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
; sacar el botón de KiCad: si no, queda un botón que llama a un .exe que ya no existe
Filename: "{app}\chip555.exe"; Parameters: "plugin --quitar"; Flags: runhidden waituntilterminated; RunOnceId: "QuitarBotonKiCad"

[UninstallDelete]
; la copia de trabajo que despliega el .exe (código y packs); las cards que generaste quedan si las movés antes
Type: filesandordirs; Name: "{localappdata}\Chip555"

[Code]
// KiCad crea Documentos\KiCad\<versión> la primera vez que se abre: ahí va el botón.
function KiCadListo: Boolean;
begin
  Result := DirExists(ExpandConstant('{userdocs}\KiCad'));
end;

function KiCadInstalado: Boolean;
begin
  Result := KiCadListo or RegKeyExists(HKLM, 'SOFTWARE\KiCad') or RegKeyExists(HKCU, 'SOFTWARE\KiCad')
    or DirExists(ExpandConstant('{commonpf64}\KiCad')) or DirExists(ExpandConstant('{commonpf32}\KiCad'));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID <> wpSelectTasks then
    Exit;
  // sin KiCad no hay casilla del botón: explicar por qué en la misma pantalla, sin ventanas emergentes
  if not KiCadListo then
  begin
    if KiCadInstalado then
      WizardForm.SelectTasksLabel.Caption := SetupMessage(msgSelectTasksLabel2) + CustomMessage('KiCadSinAbrir')
    else
      WizardForm.SelectTasksLabel.Caption := SetupMessage(msgSelectTasksLabel2) + CustomMessage('SinKiCad');
  end;
  // el texto es de varios renglones: que la etiqueta crezca y la lista de casillas quede debajo, sin pisarse
  WizardForm.SelectTasksLabel.WordWrap := True;
  WizardForm.SelectTasksLabel.AutoSize := True;
  WizardForm.TasksList.Top := WizardForm.SelectTasksLabel.Top + WizardForm.SelectTasksLabel.Height + ScaleY(12);
  WizardForm.TasksList.Height := WizardForm.TasksList.Parent.ClientHeight - WizardForm.TasksList.Top;
end;
