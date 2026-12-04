; Instalador de Windows de Chip555 (Inno Setup 6). Lo arma el workflow "instalador" de GitHub Actions:
;   iscc /DVersion=0.2.0 instalador\chip555.iss      (necesita dist\chip555.exe ya construido con PyInstaller)
;
; Pensado para alguien que nunca vio el proyecto: cada pantalla es un clic y ninguna pregunta algo que no sepa.
;   0. Idioma (8: es, en, pt, fr, de, ru, zh, ja), ya elegido el de Windows.
;   1. Licencia MIT, explicada en una línea.
;   2. "Instalar Chip555": qué hace, que funciona sin internet, dos casillas ya tildadas.
;   3. Barra de progreso (copia el .exe y agrega el botón a KiCad, sin abrir consolas).
;   4. "Apoyar a Chip555": botón Donar, opcional (se saltea si DonarURL está vacío).
;   5. "Listo": dónde está el botón y una casilla "Revisar una placa ahora".
; En una esquina, la mascota: saluda (1-2), suelda mientras instala (3), toma un café (4) y prende su LED (5).
; Sin carpeta de destino, sin pantalla de resumen, sin permisos de administrador.
; Los textos de los 8 idiomas se generaron juntos; conviene que un hablante nativo revise pt/fr/de/ru/zh/ja.

#ifndef Version
  #define Version "0.0.0"
#endif
; página para donar (PayPal): el workflow la pasa desde la variable DONAR_URL del repo
; (GitHub → Settings → Secrets and variables → Actions → Variables). Vacía = no se muestra la pantalla de donar.
#ifndef DonarURL
  #define DonarURL ""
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
; imagen lateral de la primera y la última pantalla: la mascota (dev/mascota_instalador.py la dibuja igual)
WizardImageFile=lateral.bmp,lateral@2x.bmp
UninstallDisplayIcon={app}\chip555.exe
UninstallDisplayName=Chip555
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardSizePercent=100
LicenseFile=..\LICENSE
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "zh"; MessagesFile: "idiomas\ChineseSimplified.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"

[Messages]
es.WizardSelectTasks=Instalar Chip555
en.WizardSelectTasks=Install Chip555
pt.WizardSelectTasks=Instalar o Chip555
fr.WizardSelectTasks=Installer Chip555
de.WizardSelectTasks=Chip555 installieren
ru.WizardSelectTasks=Установка Chip555
zh.WizardSelectTasks=安装 Chip555
ja.WizardSelectTasks=Chip555 のインストール
es.SelectTasksDesc=Revisa la placa de KiCad antes de mandarla a fabricar.
en.SelectTasksDesc=Checks your KiCad board before you send it to the fab.
pt.SelectTasksDesc=Revisa sua placa do KiCad antes de mandá-la para fabricação.
fr.SelectTasksDesc=Vérifie votre carte KiCad avant de l'envoyer en fabrication.
de.SelectTasksDesc=Prüft deine KiCad-Platine, bevor du sie fertigen lässt.
ru.SelectTasksDesc=Проверяет плату KiCad перед отправкой на производство.
zh.SelectTasksDesc=在送去打样之前检查你的 KiCad 电路板。
ja.SelectTasksDesc=製造に出す前に KiCad の基板をチェックします。
es.SelectTasksLabel2=Chip555 busca errores de conexión (diodos al revés, pines sin conectar, tensiones de más) y explica cuáles son y por qué. Funciona sin internet: las placas no salen de esta PC.%n%nYa está todo elegido: solo falta Instalar.
en.SelectTasksLabel2=Chip555 looks for wiring mistakes (reversed diodes, unconnected pins, over-voltage) and tells you which ones and why. It works offline: your boards never leave your PC.%n%nEverything is already selected. Click Install.
pt.SelectTasksLabel2=O Chip555 procura erros de ligação (diodos invertidos, pinos desconectados, tensão acima do limite) e mostra quais são e por quê. Funciona sem internet: suas placas não saem do seu PC.%n%nJá está tudo selecionado. Clique em Instalar.
fr.SelectTasksLabel2=Chip555 cherche les erreurs de câblage (diodes inversées, broches non connectées, surtensions) et vous dit lesquelles et pourquoi. Il fonctionne hors ligne : vos cartes ne quittent pas votre PC.%n%nTout est déjà sélectionné. Cliquez sur Installer.
de.SelectTasksLabel2=Chip555 sucht Verdrahtungsfehler (verpolte Dioden, offene Pins, Überspannung) und sagt dir, welche es sind und warum. Es arbeitet offline: deine Platinen verlassen deinen PC nicht.%n%nEs ist schon alles ausgewählt. Klicke auf Installieren.
ru.SelectTasksLabel2=Chip555 ищет ошибки соединений (перевёрнутые диоды, неподключённые выводы, превышение напряжения) и объясняет, какие и почему. Работает без интернета: ваши платы не покидают компьютер.%n%nВсё уже выбрано. Нажмите «Установить».
zh.SelectTasksLabel2=Chip555 会查找连接错误（二极管接反、引脚未连接、电压超限），并告诉你是哪些错误以及原因。它离线运行：你的电路板不会离开你的电脑。%n%n所有选项都已选好。点击“安装”。
ja.SelectTasksLabel2=Chip555 は配線ミス（ダイオードの逆接続、未接続のピン、過電圧）を見つけ、どこが、なぜ問題なのかを示します。オフラインで動作し、基板データが PC の外に出ることはありません。%n%nすべて選択済みです。「インストール」をクリックしてください。
es.LicenseLabel3=Chip555 es libre y gratuito (licencia MIT): se puede usar, copiar, modificar y compartir, también en trabajos comerciales.
en.LicenseLabel3=Chip555 is free and open source (MIT license): you can use, copy, modify and share it, including for commercial work.
pt.LicenseLabel3=O Chip555 é livre e gratuito (licença MIT): você pode usar, copiar, modificar e compartilhar, inclusive em trabalhos comerciais.
fr.LicenseLabel3=Chip555 est libre et gratuit (licence MIT) : vous pouvez l'utiliser, le copier, le modifier et le partager, y compris pour un usage commercial.
de.LicenseLabel3=Chip555 ist frei und kostenlos (MIT-Lizenz): du darfst es nutzen, kopieren, ändern und weitergeben, auch kommerziell.
ru.LicenseLabel3=Chip555 — свободная и бесплатная программа (лицензия MIT): её можно использовать, копировать, изменять и распространять, в том числе в коммерческих целях.
zh.LicenseLabel3=Chip555 是免费的开源软件（MIT 许可证）：你可以使用、复制、修改和分享它，包括用于商业用途。
ja.LicenseLabel3=Chip555 は無料のオープンソースソフトウェアです（MIT ライセンス）。商用を含め、使用・複製・改変・共有が自由にできます。
es.FinishedHeadingLabel=Listo
en.FinishedHeadingLabel=Done
pt.FinishedHeadingLabel=Pronto
fr.FinishedHeadingLabel=Terminé
de.FinishedHeadingLabel=Fertig
ru.FinishedHeadingLabel=Готово
zh.FinishedHeadingLabel=完成
ja.FinishedHeadingLabel=完了
es.FinishedLabelNoIcons=Para revisar una placa: abrir el editor de placas de KiCad y hacer clic en el botón de Chip555 (el chip con un punto naranja, arriba a la derecha).%n%nSi KiCad estaba abierto, hay que cerrarlo y volver a abrirlo para que aparezca el botón.
en.FinishedLabelNoIcons=To check a board, open the KiCad PCB editor and click the Chip555 button (the chip with an orange dot, top right).%n%nIf KiCad was open, close it and open it again so the button shows up.
pt.FinishedLabelNoIcons=Para revisar uma placa, abra o editor de placas do KiCad e clique no botão do Chip555 (o chip com um ponto laranja, no canto superior direito).%n%nSe o KiCad estava aberto, feche e abra de novo para o botão aparecer.
fr.FinishedLabelNoIcons=Pour vérifier une carte, ouvrez l'éditeur de PCB de KiCad et cliquez sur le bouton Chip555 (la puce avec un point orange, en haut à droite).%n%nSi KiCad était ouvert, fermez-le et rouvrez-le pour voir le bouton.
de.FinishedLabelNoIcons=Um eine Platine zu prüfen, öffne den Platineneditor von KiCad und klicke auf den Chip555-Knopf (der Chip mit dem orangen Punkt, oben rechts).%n%nWar KiCad geöffnet, schließe es und öffne es neu, damit der Knopf erscheint.
ru.FinishedLabelNoIcons=Чтобы проверить плату, откройте редактор плат KiCad и нажмите кнопку Chip555 (микросхема с оранжевой точкой, вверху справа).%n%nЕсли KiCad был открыт, закройте и снова откройте его, чтобы кнопка появилась.
zh.FinishedLabelNoIcons=要检查电路板，请打开 KiCad 的 PCB 编辑器，点击 Chip555 按钮（右上角带橙色圆点的芯片图标）。%n%n如果 KiCad 之前已打开，请关闭后重新打开，按钮才会出现。
ja.FinishedLabelNoIcons=基板をチェックするには、KiCad の PCB エディターを開き、Chip555 ボタン（右上のオレンジの点がついたチップ）をクリックします。%n%nKiCad を開いていた場合は、一度閉じて開き直すとボタンが表示されます。
es.FinishedLabel=Para revisar una placa: abrir el editor de placas de KiCad y hacer clic en el botón de Chip555 (el chip con un punto naranja, arriba a la derecha). También está el acceso "Chip555 - Revisar placa" en el escritorio.%n%nSi KiCad estaba abierto, hay que cerrarlo y volver a abrirlo para que aparezca el botón.
en.FinishedLabel=To check a board, open the KiCad PCB editor and click the Chip555 button (the chip with an orange dot, top right). You can also use "Chip555 - Check board" on your desktop.%n%nIf KiCad was open, close it and open it again so the button shows up.
pt.FinishedLabel=Para revisar uma placa, abra o editor de placas do KiCad e clique no botão do Chip555 (o chip com um ponto laranja, no canto superior direito). Você também pode usar "Chip555 - Revisar placa" na área de trabalho.%n%nSe o KiCad estava aberto, feche e abra de novo para o botão aparecer.
fr.FinishedLabel=Pour vérifier une carte, ouvrez l'éditeur de PCB de KiCad et cliquez sur le bouton Chip555 (la puce avec un point orange, en haut à droite). Vous pouvez aussi utiliser "Chip555 - Vérifier une carte" sur le bureau.%n%nSi KiCad était ouvert, fermez-le et rouvrez-le pour voir le bouton.
de.FinishedLabel=Um eine Platine zu prüfen, öffne den Platineneditor von KiCad und klicke auf den Chip555-Knopf (der Chip mit dem orangen Punkt, oben rechts). Du kannst auch "Chip555 - Platine prüfen" auf dem Desktop verwenden.%n%nWar KiCad geöffnet, schließe es und öffne es neu, damit der Knopf erscheint.
ru.FinishedLabel=Чтобы проверить плату, откройте редактор плат KiCad и нажмите кнопку Chip555 (микросхема с оранжевой точкой, вверху справа). Можно также использовать ярлык «Chip555 - Проверить плату» на рабочем столе.%n%nЕсли KiCad был открыт, закройте и снова откройте его, чтобы кнопка появилась.
zh.FinishedLabel=要检查电路板，请打开 KiCad 的 PCB 编辑器，点击 Chip555 按钮（右上角带橙色圆点的芯片图标）。也可以使用桌面上的“Chip555 - 检查电路板”。%n%n如果 KiCad 之前已打开，请关闭后重新打开，按钮才会出现。
ja.FinishedLabel=基板をチェックするには、KiCad の PCB エディターを開き、Chip555 ボタン（右上のオレンジの点がついたチップ）をクリックします。デスクトップの「Chip555 - 基板をチェック」も使えます。%n%nKiCad を開いていた場合は、一度閉じて開き直すとボタンが表示されます。

[CustomMessages]
es.TareaKiCad=Agregar el botón "Revisar con Chip555" a KiCad
en.TareaKiCad=Add the "Check with Chip555" button to KiCad
pt.TareaKiCad=Adicionar o botão "Revisar com Chip555" ao KiCad
fr.TareaKiCad=Ajouter le bouton "Vérifier avec Chip555" à KiCad
de.TareaKiCad=Knopf "Mit Chip555 prüfen" zu KiCad hinzufügen
ru.TareaKiCad=Добавить в KiCad кнопку «Проверить с Chip555»
zh.TareaKiCad=在 KiCad 中添加“用 Chip555 检查”按钮
ja.TareaKiCad=KiCad に「Chip555 でチェック」ボタンを追加する
es.TareaEscritorio=Crear un acceso directo en el escritorio
en.TareaEscritorio=Create a desktop shortcut
pt.TareaEscritorio=Criar um atalho na área de trabalho
fr.TareaEscritorio=Créer un raccourci sur le bureau
de.TareaEscritorio=Verknüpfung auf dem Desktop erstellen
ru.TareaEscritorio=Создать ярлык на рабочем столе
zh.TareaEscritorio=创建桌面快捷方式
ja.TareaEscritorio=デスクトップにショートカットを作成する
es.AgregandoBoton=Agregando el botón a KiCad...
en.AgregandoBoton=Adding the button to KiCad...
pt.AgregandoBoton=Adicionando o botão ao KiCad...
fr.AgregandoBoton=Ajout du bouton à KiCad...
de.AgregandoBoton=Knopf wird zu KiCad hinzugefügt...
ru.AgregandoBoton=Добавление кнопки в KiCad...
zh.AgregandoBoton=正在向 KiCad 添加按钮...
ja.AgregandoBoton=KiCad にボタンを追加しています...
es.RevisarAhora=Revisar una placa ahora
en.RevisarAhora=Check a board now
pt.RevisarAhora=Revisar uma placa agora
fr.RevisarAhora=Vérifier une carte maintenant
de.RevisarAhora=Jetzt eine Platine prüfen
ru.RevisarAhora=Проверить плату сейчас
zh.RevisarAhora=立即检查电路板
ja.RevisarAhora=今すぐ基板をチェックする
es.SinKiCad=%n%nKiCad no está instalado en esta PC. Chip555 funciona igual (se elige el archivo de la placa), pero para tener el botón hay que instalar KiCad desde kicad.org y después usar "Agregar el botón a KiCad" en el menú Inicio.
en.SinKiCad=%n%nKiCad was not found on this PC. Chip555 still works (you pick the board file), but to get the button install KiCad from kicad.org and then use "Add the button to KiCad" in the Start menu.
pt.SinKiCad=%n%nO KiCad não foi encontrado neste PC. O Chip555 funciona mesmo assim (você escolhe o arquivo da placa), mas para ter o botão instale o KiCad em kicad.org e depois use "Adicionar o botão ao KiCad" no menu Iniciar.
fr.SinKiCad=%n%nKiCad est introuvable sur ce PC. Chip555 fonctionne quand même (vous choisissez le fichier de la carte), mais pour avoir le bouton installez KiCad depuis kicad.org puis utilisez "Ajouter le bouton à KiCad" dans le menu Démarrer.
de.SinKiCad=%n%nKiCad wurde auf diesem PC nicht gefunden. Chip555 funktioniert trotzdem (du wählst die Platinendatei), aber für den Knopf installiere KiCad von kicad.org und nutze danach "Knopf zu KiCad hinzufügen" im Startmenü.
ru.SinKiCad=%n%nKiCad на этом компьютере не найден. Chip555 всё равно работает (вы выбираете файл платы), но для кнопки установите KiCad с kicad.org, а затем выберите «Добавить кнопку в KiCad» в меню «Пуск».
zh.SinKiCad=%n%n此电脑上未找到 KiCad。Chip555 仍然可以使用（你选择电路板文件），但要获得按钮，请从 kicad.org 安装 KiCad，然后在开始菜单中使用“在 KiCad 中添加按钮”。
ja.SinKiCad=%n%nこの PC に KiCad が見つかりません。Chip555 はそのまま使えます（基板ファイルを選択します）が、ボタンを使うには kicad.org から KiCad をインストールし、スタートメニューの「KiCad にボタンを追加」を実行してください。
es.KiCadSinAbrir=%n%nKiCad está instalado pero nunca se abrió. Hay que abrirlo una vez y después usar "Agregar el botón a KiCad" en el menú Inicio.
en.KiCadSinAbrir=%n%nKiCad is installed but has never been opened. Open it once, then use "Add the button to KiCad" in the Start menu.
pt.KiCadSinAbrir=%n%nO KiCad está instalado mas nunca foi aberto. Abra-o uma vez e depois use "Adicionar o botão ao KiCad" no menu Iniciar.
fr.KiCadSinAbrir=%n%nKiCad est installé mais n'a jamais été ouvert. Ouvrez-le une fois, puis utilisez "Ajouter le bouton à KiCad" dans le menu Démarrer.
de.KiCadSinAbrir=%n%nKiCad ist installiert, wurde aber noch nie geöffnet. Öffne es einmal und nutze danach "Knopf zu KiCad hinzufügen" im Startmenü.
ru.KiCadSinAbrir=%n%nKiCad установлен, но ещё ни разу не запускался. Откройте его один раз, затем выберите «Добавить кнопку в KiCad» в меню «Пуск».
zh.KiCadSinAbrir=%n%nKiCad 已安装但从未打开过。请先打开一次，然后在开始菜单中使用“在 KiCad 中添加按钮”。
ja.KiCadSinAbrir=%n%nKiCad はインストールされていますが、まだ一度も起動されていません。一度起動してから、スタートメニューの「KiCad にボタンを追加」を実行してください。
es.MenuRevisar=Revisar una placa con Chip555
en.MenuRevisar=Check a board with Chip555
pt.MenuRevisar=Revisar uma placa com o Chip555
fr.MenuRevisar=Vérifier une carte avec Chip555
de.MenuRevisar=Platine mit Chip555 prüfen
ru.MenuRevisar=Проверить плату с Chip555
zh.MenuRevisar=用 Chip555 检查电路板
ja.MenuRevisar=Chip555 で基板をチェック
es.MenuBoton=Agregar el botón a KiCad
en.MenuBoton=Add the button to KiCad
pt.MenuBoton=Adicionar o botão ao KiCad
fr.MenuBoton=Ajouter le bouton à KiCad
de.MenuBoton=Knopf zu KiCad hinzufügen
ru.MenuBoton=Добавить кнопку в KiCad
zh.MenuBoton=在 KiCad 中添加按钮
ja.MenuBoton=KiCad にボタンを追加
es.MenuArreglar=Corregir mi librería de símbolos
en.MenuArreglar=Fix my symbol library
pt.MenuArreglar=Corrigir minha biblioteca de símbolos
fr.MenuArreglar=Corriger ma bibliothèque de symboles
de.MenuArreglar=Meine Symbolbibliothek korrigieren
ru.MenuArreglar=Исправить мою библиотеку символов
zh.MenuArreglar=修复我的符号库
ja.MenuArreglar=シンボルライブラリを修正
es.Escritorio=Chip555 - Revisar placa
en.Escritorio=Chip555 - Check board
pt.Escritorio=Chip555 - Revisar placa
fr.Escritorio=Chip555 - Vérifier une carte
de.Escritorio=Chip555 - Platine prüfen
ru.Escritorio=Chip555 - Проверить плату
zh.Escritorio=Chip555 - 检查电路板
ja.Escritorio=Chip555 - 基板をチェック
es.DonarTitulo=Apoyar a Chip555
en.DonarTitulo=Support Chip555
pt.DonarTitulo=Apoie o Chip555
fr.DonarTitulo=Soutenir Chip555
de.DonarTitulo=Chip555 unterstützen
ru.DonarTitulo=Поддержать Chip555
zh.DonarTitulo=支持 Chip555
ja.DonarTitulo=Chip555 を支援する
es.DonarDesc=Es gratis y lo va a seguir siendo.
en.DonarDesc=It is free and will stay free.
pt.DonarDesc=É gratuito e vai continuar sendo.
fr.DonarDesc=Il est gratuit et le restera.
de.DonarDesc=Es ist kostenlos und bleibt es auch.
ru.DonarDesc=Программа бесплатна и такой останется.
zh.DonarDesc=它是免费的，并将一直免费。
ja.DonarDesc=無料で、これからも無料です。
es.DonarTexto=Chip555 lo hace una sola persona en su tiempo libre. Si evitó una placa mal fabricada, una donación ayuda a sumar reglas y a revisar más Chip Cards.%n%nEs opcional: Siguiente para terminar.
en.DonarTexto=Chip555 is made by one person in their spare time. If it saved you a bad board run, a donation helps add rules and review more Chip Cards.%n%nThis is optional: click Next to finish.
pt.DonarTexto=O Chip555 é feito por uma pessoa no tempo livre. Se ele evitou uma placa mal fabricada, uma doação ajuda a adicionar regras e revisar mais Chip Cards.%n%nÉ opcional: clique em Avançar para terminar.
fr.DonarTexto=Chip555 est fait par une seule personne sur son temps libre. S'il vous a évité une carte ratée, un don aide à ajouter des règles et à vérifier plus de Chip Cards.%n%nC'est facultatif : cliquez sur Suivant pour terminer.
de.DonarTexto=Chip555 wird von einer einzelnen Person in ihrer Freizeit entwickelt. Wenn es dir eine fehlerhafte Platine erspart hat, hilft eine Spende, mehr Regeln und geprüfte Chip Cards hinzuzufügen.%n%nDas ist freiwillig: klicke auf Weiter, um abzuschließen.
ru.DonarTexto=Chip555 делает один человек в свободное время. Если программа уберегла вас от неудачной платы, пожертвование поможет добавить новые правила и проверить больше Chip Cards.%n%nЭто необязательно: нажмите «Далее», чтобы завершить.
zh.DonarTexto=Chip555 由一个人利用业余时间开发。如果它帮你避免了一次失败的打样，捐赠可以帮助增加更多规则、审核更多 Chip Cards。%n%n这是可选的：点击“下一步”完成安装。
ja.DonarTexto=Chip555 は一人の開発者が空き時間に作っています。失敗した基板を防げたなら、寄付がルールの追加や Chip Cards のレビューの助けになります。%n%nこれは任意です。「次へ」をクリックして終了してください。
es.DonarBoton=Donar
en.DonarBoton=Donate
pt.DonarBoton=Doar
fr.DonarBoton=Faire un don
de.DonarBoton=Spenden
ru.DonarBoton=Пожертвовать
zh.DonarBoton=捐赠
ja.DonarBoton=寄付する
es.BotonFallo=Windows no dejó agregar el botón a KiCad. Suele ser el "Acceso controlado a carpetas" de Seguridad de Windows.%n%nChip555 ya está instalado y funciona. Para tener el botón: en Seguridad de Windows → Protección contra ransomware → Permitir una aplicación, agregar chip555.exe, y después usar "Agregar el botón a KiCad" en el menú Inicio.
en.BotonFallo=Windows did not let Chip555 add the button to KiCad. This is usually "Controlled folder access" in Windows Security.%n%nChip555 is installed and works. To get the button: in Windows Security → Ransomware protection → Allow an app, add chip555.exe, then use "Add the button to KiCad" in the Start menu.
pt.BotonFallo=O Windows não deixou adicionar o botão ao KiCad. Normalmente é o "Acesso controlado a pastas" da Segurança do Windows.%n%nO Chip555 já está instalado e funciona. Para ter o botão: em Segurança do Windows → Proteção contra ransomware → Permitir um aplicativo, adicione chip555.exe e depois use "Adicionar o botão ao KiCad" no menu Iniciar.
fr.BotonFallo=Windows n'a pas laissé Chip555 ajouter le bouton à KiCad. C'est souvent « Dossiers contrôlés » de la Sécurité Windows.%n%nChip555 est installé et fonctionne. Pour avoir le bouton : Sécurité Windows → Protection contre les ransomware → Autoriser une application, ajoutez chip555.exe, puis utilisez « Ajouter le bouton à KiCad » dans le menu Démarrer.
de.BotonFallo=Windows hat das Hinzufügen der Schaltfläche zu KiCad blockiert. Meist ist das der „überwachte Ordnerzugriff“ der Windows-Sicherheit.%n%nChip555 ist installiert und funktioniert. Für die Schaltfläche: Windows-Sicherheit → Ransomware-Schutz → App zulassen, chip555.exe hinzufügen und dann „Schaltfläche zu KiCad hinzufügen“ im Startmenü verwenden.
ru.BotonFallo=Windows не позволила добавить кнопку в KiCad. Обычно это «Контролируемый доступ к папкам» в Безопасности Windows.%n%nChip555 установлен и работает. Чтобы получить кнопку: Безопасность Windows → Защита от программ-шантажистов → Разрешить работу приложения, добавьте chip555.exe и затем используйте «Добавить кнопку в KiCad» в меню «Пуск».
zh.BotonFallo=Windows 阻止了向 KiCad 添加按钮，通常是 Windows 安全中心的“受控文件夹访问”。%n%nChip555 已安装并可正常使用。要获得按钮：在 Windows 安全中心 → 勒索软件防护 → 允许应用，添加 chip555.exe，然后在开始菜单中使用“向 KiCad 添加按钮”。
ja.BotonFallo=Windows によって KiCad へのボタン追加がブロックされました。多くの場合、Windows セキュリティの「コントロールされたフォルダー アクセス」が原因です。%n%nChip555 はインストール済みで使用できます。ボタンを使うには、Windows セキュリティ → ランサムウェア防止 → アプリを許可 で chip555.exe を追加し、スタートメニューの「KiCad にボタンを追加」を実行してください。


[Tasks]
Name: "kicad"; Description: "{cm:TareaKiCad}"; Check: KiCadListo
Name: "escritorio"; Description: "{cm:TareaEscritorio}"

[Files]
Source: "..\dist\chip555.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "chip555.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\docs\THIRD_PARTY.md"; DestDir: "{app}"; DestName: "THIRD_PARTY.txt"; Flags: ignoreversion
; cuadros de la mascota (dev/mascota_instalador.py): solo para las pantallas, no se instalan
Source: "mascota\*.bmp"; Flags: dontcopy

[Icons]
Name: "{group}\{cm:MenuRevisar}"; Filename: "{app}\chip555.exe"; Parameters: "revisar"; IconFilename: "{app}\chip555.ico"
Name: "{group}\{cm:MenuBoton}"; Filename: "{app}\chip555.exe"; Parameters: "plugin --pausa"; IconFilename: "{app}\chip555.ico"
Name: "{group}\{cm:MenuArreglar}"; Filename: "{app}\chip555.exe"; Parameters: "arreglar --pausa"; IconFilename: "{app}\chip555.ico"
Name: "{group}\{cm:UninstallProgram,Chip555}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{cm:Escritorio}"; Filename: "{app}\chip555.exe"; Parameters: "revisar"; IconFilename: "{app}\chip555.ico"; Tasks: escritorio

[Run]
; el botón de KiCad se agrega en CurStepChanged: así se ve si Windows lo bloqueó y se explica qué hacer
; pantalla final
Filename: "{app}\chip555.exe"; Parameters: "revisar"; Description: "{cm:RevisarAhora}"; Flags: postinstall nowait skipifsilent

[UninstallRun]
; sacar el botón de KiCad: si no, queda un botón que llama a un .exe que ya no existe
Filename: "{app}\chip555.exe"; Parameters: "plugin --quitar"; Flags: runhidden waituntilterminated; RunOnceId: "QuitarBotonKiCad"

[UninstallDelete]
; la copia de trabajo que despliega el .exe (código y packs); las cards que generaste quedan si las movés antes
Type: filesandordirs; Name: "{localappdata}\Chip555"
Type: files; Name: "{app}\idioma.txt"

[Code]
var
  PaginaDonar: TOutputMsgWizardPage;
  // mascota: un TBitmapImage por cuadro; se muestra uno solo por vez
  Cuadros: array of TBitmapImage;
  Escena: array of String;
  Cuadro, Mostrado, IdTimer: Integer;

function SetTimer(hWnd, nIDEvent, uElapse, lpTimerFunc: LongWord): LongWord;
  external 'SetTimer@user32.dll stdcall';
function KillTimer(hWnd, nIDEvent: LongWord): LongWord;
  external 'KillTimer@user32.dll stdcall';

procedure CargarEscena(Nombre: String; Cantidad: Integer; Padre: TWinControl);
var
  i, n: Integer;
  Archivo: String;
begin
  for i := 0 to Cantidad - 1 do
  begin
    Archivo := Nombre + IntToStr(i) + '.bmp';
    ExtractTemporaryFile(Archivo);
    n := GetArrayLength(Cuadros);
    SetArrayLength(Cuadros, n + 1);
    SetArrayLength(Escena, n + 1);
    Cuadros[n] := TBitmapImage.Create(WizardForm);
    Cuadros[n].Parent := Padre;
    Cuadros[n].Bitmap.LoadFromFile(ExpandConstant('{tmp}\') + Archivo);
    Cuadros[n].Width := ScaleX(Cuadros[n].Bitmap.Width);
    Cuadros[n].Height := ScaleY(Cuadros[n].Bitmap.Height);
    Cuadros[n].Stretch := True;
    Cuadros[n].BackColor := clWhite;
    Cuadros[n].Visible := False;
    if Padre = WizardForm.MainPanel then
    begin
      Cuadros[n].Left := Padre.ClientWidth - Cuadros[n].Width - ScaleX(6);
      Cuadros[n].Top := (Padre.ClientHeight - Cuadros[n].Height) div 2;
    end else begin
      Cuadros[n].Left := Padre.ClientWidth - Cuadros[n].Width - ScaleX(16);
      Cuadros[n].Top := Padre.ClientHeight - Cuadros[n].Height - ScaleY(8);
    end;
    Escena[n] := Nombre;
  end;
end;

function EscenaDePagina: String;
begin
  case WizardForm.CurPageID of
    wpInstalling: Result := 'trabajando';
    wpFinished: Result := 'listo';
  else
    if (PaginaDonar <> nil) and (WizardForm.CurPageID = PaginaDonar.ID) then
      Result := 'cafe'
    else
      Result := 'hola';
  end;
end;

procedure TickMascota(H, Msg, Id, Tiempo: LongWord);
var
  i, Primero, Total: Integer;
  Nombre: String;
begin
  Nombre := EscenaDePagina;
  Primero := -1;
  Total := 0;
  for i := 0 to GetArrayLength(Escena) - 1 do
    if Escena[i] = Nombre then
    begin
      if Primero < 0 then
        Primero := i;
      Total := Total + 1;
    end;
  if Total = 0 then
    Exit;
  Cuadro := Cuadro + 1;
  i := Primero + (Cuadro mod Total);
  if (Mostrado >= 0) and (Mostrado <> i) then
    Cuadros[Mostrado].Visible := False;
  Cuadros[i].Visible := True;
  Mostrado := i;
end;

procedure IniciarMascota;
begin
  Mostrado := -1;
  try
    WizardForm.WizardSmallBitmapImage.Visible := False;  // la mascota ocupa ese lugar
    CargarEscena('hola', 8, WizardForm.MainPanel);
    CargarEscena('trabajando', 8, WizardForm.MainPanel);
    CargarEscena('cafe', 6, WizardForm.MainPanel);
    CargarEscena('listo', 8, WizardForm.FinishedPage);
    // que el título y la descripción de cada pantalla no pasen por debajo de la mascota
    WizardForm.PageNameLabel.Width := Cuadros[0].Left - WizardForm.PageNameLabel.Left - ScaleX(8);
    WizardForm.PageDescriptionLabel.Width := Cuadros[0].Left - WizardForm.PageDescriptionLabel.Left - ScaleX(8);
    IdTimer := SetTimer(0, 0, 130, CreateCallback(@TickMascota));
  except
    // si algo falla con la mascota, el instalador sigue igual, sin ella
    WizardForm.WizardSmallBitmapImage.Visible := True;
  end;
end;

procedure DeinitializeSetup;
begin
  if IdTimer <> 0 then
    KillTimer(0, IdTimer);
end;

procedure AbrirDonar(Sender: TObject);
var
  Codigo: Integer;
begin
  ShellExec('open', '{#DonarURL}', '', '', SW_SHOWNORMAL, ewNoWait, Codigo);
end;

procedure InitializeWizard;
var
  Boton: TNewButton;
begin
  IniciarMascota;
  if '{#DonarURL}' = '' then
    Exit;
  // después de instalar, antes de "Listo": como el "gracias" de WinRAR, pero sin obligar a nada
  PaginaDonar := CreateOutputMsgPage(wpInstalling, CustomMessage('DonarTitulo'), CustomMessage('DonarDesc'),
    CustomMessage('DonarTexto'));
  Boton := TNewButton.Create(PaginaDonar);
  Boton.Parent := PaginaDonar.Surface;
  Boton.Caption := CustomMessage('DonarBoton');
  Boton.Width := ScaleX(120);
  Boton.Height := WizardForm.NextButton.Height;
  Boton.Top := PaginaDonar.MsgLabel.Top + PaginaDonar.MsgLabel.Height + ScaleY(16);
  Boton.OnClick := @AbrirDonar;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  CodigoBoton: Integer;
begin
  // el idioma elegido acá es el que usa Chip555 para sus mensajes e informes
  if CurStep = ssPostInstall then
  begin
    SaveStringToFile(ExpandConstant('{app}\idioma.txt'), ActiveLanguage, False);
    if WizardIsTaskSelected('kicad') then
    begin
      // sin ventana; si falla (Acceso controlado a carpetas, Documentos de solo lectura) se dice en vez de callarlo
      WizardForm.StatusLabel.Caption := CustomMessage('AgregandoBoton');
      if not Exec(ExpandConstant('{app}\chip555.exe'), 'plugin', '', SW_HIDE, ewWaitUntilTerminated, CodigoBoton)
         or (CodigoBoton <> 0) then
        SuppressibleMsgBox(CustomMessage('BotonFallo'), mbInformation, MB_OK, IDOK);
    end;
  end;
end;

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
  // sin página "Listo para instalar", este botón ya instala: que lo diga (el texto de arriba dice "solo falta Instalar")
  WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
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
