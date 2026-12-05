import locale

SUPPORTED_LANGS = {
    "en": "English",
    "es": "Español",
    "pt": "Português",
    "fr": "Français",
    "de": "Deutsch",
    "ru": "Русский",
    "zh": "中文",
    "ja": "日本語",
}

STRINGS = {
    "en": {
        "uploading": "↳ Uploading datasheets...",
        "ready": "● Ready on bench",
        "api_error": "● API Error",
        "alert_detected": "● Alert detected",
        "analyzing": "↳ Analyzing datasheets...",
        "adding_files": "↳ Adding files...",
        "placeholder": "Ask a hardware question or type /help for commands...",
        "status_bar": "/help commands │ /capture │ /pin{pin} │ /lang │ {n} docs │ Drop PDF/CSV here",
        "img_attached": "  ↳ [📷 Screenshot attached]",
        "sys_loaded": "Datasheets loaded: `{files}`",
        "sys_empty": "No PDFs yet. Drag & drop a datasheet or `bom.csv` onto this window.",
        "sys_added": "File added",
        "sys_pin_on": "Window pinned on top.",
        "sys_pin_off": "Window unpinned.",
        "sys_unknown_cmd": "Unknown command: `{cmd}`. Type `/help`.",
        "sys_lang_changed": "Language set to **{name}** (`{code}`).",
        "sys_lang_usage": "Available languages: {list}\nUsage: `/lang es` or `/lang en`",
        "default_img_prompt": "Analyze this screenshot. What do you see and are there any electrical or PCB design issues?",
        "help_title": "● Available commands",
        "help_table": (
            "| Command | Action |\n"
            "| :--- | :--- |\n"
            "| `/capture` | Snip screen (schematic / DRC error) |\n"
            "| `/pin` | Toggle always-on-top over KiCad |\n"
            "| `/reload` | Reload PDFs and BOM from folder |\n"
            "| `/lang <code>` | Change UI language (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Change Gemini API Key |\n"
            "| `/rutear <placa>` | Route what is missing into a copy of the board |\n"
            "| `/clear` | Clear console history |\n"
            "| `/exit` | Close CHIP-555 |"
        ),
        "key_title": "Configure API Key — CHIP-555",
        "key_label": "Paste your free Google AI Studio API Key (aistudio.google.com):",
        "btn_cancel": "Cancel",
        "btn_save": "Save",
    },
    "es": {
        "uploading": "↳ Subiendo datasheets...",
        "ready": "● Listo en banco",
        "api_error": "● Error de API",
        "alert_detected": "● Alerta detectada",
        "analyzing": "↳ Analizando datasheets...",
        "adding_files": "↳ Agregando archivos...",
        "placeholder": "Escribe tu consulta técnica o /help para ver comandos...",
        "status_bar": "/help comandos │ /capture │ /pin{pin} │ /lang │ {n} docs │ Arrastra PDF/CSV aquí",
        "img_attached": "  ↳ [📷 Captura de pantalla adjunta]",
        "sys_loaded": "Datasheets cargados: `{files}`",
        "sys_empty": "Sin PDFs todavía. Arrastra un datasheet o `bom.csv` a esta ventana.",
        "sys_added": "Archivo agregado",
        "sys_pin_on": "Ventana fijada encima de todo.",
        "sys_pin_off": "Ventana en modo normal.",
        "sys_unknown_cmd": "Comando desconocido: `{cmd}`. Escribe `/help`.",
        "sys_lang_changed": "Idioma cambiado a **{name}** (`{code}`).",
        "sys_lang_usage": "Idiomas disponibles: {list}\nUso: `/lang es` o `/lang en`",
        "default_img_prompt": "Analiza esta captura de pantalla. ¿Qué ves y hay algún error técnico o de diseño?",
        "help_title": "● Comandos disponibles",
        "help_table": (
            "| Comando | Acción |\n"
            "| :--- | :--- |\n"
            "| `/capture` | Recortar pantalla (esquemático / error DRC) |\n"
            "| `/pin` | Fijar o desfijar la consola encima de KiCad |\n"
            "| `/reload` | Recargar los PDFs y BOM de la carpeta |\n"
            "| `/lang <cód>` | Cambiar idioma (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Cambiar tu API Key de Gemini |\n"
            "| `/rutear <placa>` | Rutea lo que falta en una copia de la placa |\n"
            "| `/clear` | Limpiar el historial de la consola |\n"
            "| `/exit` | Cerrar CHIP-555 |"
        ),
        "key_title": "Configurar API Key — CHIP-555",
        "key_label": "Pega tu API Key gratuita de Google AI Studio (aistudio.google.com):",
        "btn_cancel": "Cancelar",
        "btn_save": "Guardar",
    },
    "pt": {
        "uploading": "↳ Enviando datasheets...",
        "ready": "● Pronto na bancada",
        "api_error": "● Erro de API",
        "alert_detected": "● Alerta detectado",
        "analyzing": "↳ Analisando datasheets...",
        "adding_files": "↳ Adicionando arquivos...",
        "placeholder": "Digite sua dúvida técnica ou /help para comandos...",
        "status_bar": "/help comandos │ /capture │ /pin{pin} │ /lang │ {n} docs │ Arraste PDF/CSV aqui",
        "img_attached": "  ↳ [📷 Captura de tela anexada]",
        "sys_loaded": "Datasheets carregados: `{files}`",
        "sys_empty": "Nenhum PDF ainda. Arraste um datasheet ou `bom.csv` para esta janela.",
        "sys_added": "Arquivo adicionado",
        "sys_pin_on": "Janela fixada no topo.",
        "sys_pin_off": "Janela desafixada.",
        "sys_unknown_cmd": "Comando desconhecido: `{cmd}`. Digite `/help`.",
        "sys_lang_changed": "Idioma alterado para **{name}** (`{code}`).",
        "sys_lang_usage": "Idiomas disponíveis: {list}\nUso: `/lang pt` ou `/lang en`",
        "default_img_prompt": "Analise esta captura de tela. O que você vê e há algum erro de hardware ou PCB?",
        "help_title": "● Comandos disponíveis",
        "help_table": (
            "| Comando | Ação |\n"
            "| :--- | :--- |\n"
            "| `/capture` | Recortar tela (esquemático / erro DRC) |\n"
            "| `/pin` | Fixar ou desafixar acima do KiCad |\n"
            "| `/reload` | Recarregar PDFs e BOM da pasta |\n"
            "| `/lang <cód>` | Mudar idioma (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Alterar API Key do Gemini |\n"
            "| `/rutear <placa>` | Roteia o que falta numa cópia da placa |\n"
            "| `/clear` | Limpar histórico |\n"
            "| `/exit` | Fechar CHIP-555 |"
        ),
        "key_title": "Configurar API Key — CHIP-555",
        "key_label": "Cole sua API Key gratuita do Google AI Studio (aistudio.google.com):",
        "btn_cancel": "Cancelar",
        "btn_save": "Salvar",
    },
    "fr": {
        "uploading": "↳ Envoi des datasheets...",
        "ready": "● Prêt sur le banc",
        "api_error": "● Erreur API",
        "alert_detected": "● Alerte détectée",
        "analyzing": "↳ Analyse des datasheets...",
        "adding_files": "↳ Ajout des fichiers...",
        "placeholder": "Posez une question technique ou tapez /help...",
        "status_bar": "/help commandes │ /capture │ /pin{pin} │ /lang │ {n} docs │ Glissez PDF/CSV ici",
        "img_attached": "  ↳ [📷 Capture d'écran jointe]",
        "sys_loaded": "Datasheets chargés : `{files}`",
        "sys_empty": "Aucun PDF. Glissez-déposez un datasheet ou `bom.csv` ici.",
        "sys_added": "Fichier ajouté",
        "sys_pin_on": "Fenêtre épinglée au premier plan.",
        "sys_pin_off": "Fenêtre désépinglée.",
        "sys_unknown_cmd": "Commande inconnue : `{cmd}`. Tapez `/help`.",
        "sys_lang_changed": "Langue définie sur **{name}** (`{code}`).",
        "sys_lang_usage": "Langues disponibles : {list}\nUsage : `/lang fr` ou `/lang en`",
        "default_img_prompt": "Analysez cette capture d'écran. Que voyez-vous et y a-t-il des erreurs de conception ?",
        "help_title": "● Commandes disponibles",
        "help_table": (
            "| Commande | Action |\n"
            "| :--- | :--- |\n"
            "| `/capture` | Capturer l'écran (schéma / erreur DRC) |\n"
            "| `/pin` | Épingler au-dessus de KiCad |\n"
            "| `/reload` | Recharger les PDF et le BOM |\n"
            "| `/lang <code>` | Changer la langue (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Modifier la clé API Gemini |\n"
            "| `/rutear <placa>` | Route ce qui manque dans une copie de la carte |\n"
            "| `/clear` | Effacer la console |\n"
            "| `/exit` | Quitter CHIP-555 |"
        ),
        "key_title": "Configurer la clé API — CHIP-555",
        "key_label": "Collez votre clé API Google AI Studio (aistudio.google.com) :",
        "btn_cancel": "Annuler",
        "btn_save": "Enregistrer",
    },
    "de": {
        "uploading": "↳ Datenblätter werden hochgeladen...",
        "ready": "● Bereit am Arbeitsplatz",
        "api_error": "● API-Fehler",
        "alert_detected": "● Warnung erkannt",
        "analyzing": "↳ Datenblätter werden analysiert...",
        "adding_files": "↳ Dateien werden hinzugefügt...",
        "placeholder": "Hardware-Frage stellen oder /help eingeben...",
        "status_bar": "/help Befehle │ /capture │ /pin{pin} │ /lang │ {n} Docs │ PDF/CSV hierher ziehen",
        "img_attached": "  ↳ [📷 Screenshot angehängt]",
        "sys_loaded": "Geladene Datenblätter: `{files}`",
        "sys_empty": "Noch keine PDFs. Ziehen Sie ein Datenblatt oder `bom.csv` hierher.",
        "sys_added": "Datei hinzugefügt",
        "sys_pin_on": "Fenster im Vordergrund fixiert.",
        "sys_pin_off": "Fenster-Fixierung aufgehoben.",
        "sys_unknown_cmd": "Unbekannter Befehl: `{cmd}`. `/help` eingeben.",
        "sys_lang_changed": "Sprache auf **{name}** (`{code}`) geändert.",
        "sys_lang_usage": "Verfügbare Sprachen: {list}\nNutzung: `/lang de` oder `/lang en`",
        "default_img_prompt": "Analysiere diesen Screenshot. Was siehst du und gibt es Hardware- oder PCB-Fehler?",
        "help_title": "● Verfügbare Befehle",
        "help_table": (
            "| Befehl | Aktion |\n"
            "| :--- | :--- |\n"
            "| `/capture` | Bildschirmbereich ausschneiden (Schaltplan / DRC) |\n"
            "| `/pin` | Immer im Vordergrund über KiCad |\n"
            "| `/reload` | PDFs und BOM neu laden |\n"
            "| `/lang <Code>` | Sprache ändern (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Gemini API-Schlüssel ändern |\n"
            "| `/rutear <placa>` | Routet, was fehlt, in eine Kopie der Platine |\n"
            "| `/clear` | Verlauf löschen |\n"
            "| `/exit` | CHIP-555 schließen |"
        ),
        "key_title": "API-Schlüssel konfigurieren — CHIP-555",
        "key_label": "Google AI Studio API-Schlüssel einfügen (aistudio.google.com):",
        "btn_cancel": "Abbrechen",
        "btn_save": "Speichern",
    },
    "ru": {
        "uploading": "↳ Загрузка даташитов...",
        "ready": "● Готов к работе",
        "api_error": "● Ошибка API",
        "alert_detected": "● Обнаружена проблема",
        "analyzing": "↳ Анализ даташитов...",
        "adding_files": "↳ Добавление файлов...",
        "placeholder": "Задайте вопрос по схеме или введите /help...",
        "status_bar": "/help команды │ /capture │ /pin{pin} │ /lang │ {n} док. │ Перетащите PDF/CSV сюда",
        "img_attached": "  ↳ [📷 Скриншот прикреплён]",
        "sys_loaded": "Загружены даташиты: `{files}`",
        "sys_empty": "PDF пока нет. Перетащите даташит или `bom.csv` в это окно.",
        "sys_added": "Файл добавлен",
        "sys_pin_on": "Окно закреплено поверх всех.",
        "sys_pin_off": "Окно откреплено.",
        "sys_unknown_cmd": "Неизвестная команда: `{cmd}`. Введите `/help`.",
        "sys_lang_changed": "Язык изменён на **{name}** (`{code}`).",
        "sys_lang_usage": "Доступные языки: {list}\nПример: `/lang ru` или `/lang en`",
        "default_img_prompt": "Проанализируй этот скриншот. Что на нём и есть ли ошибки в схеме или разводке?",
        "help_title": "● Доступные команды",
        "help_table": (
            "| Команда | Действие |\n"
            "| :--- | :--- |\n"
            "| `/capture` | Скриншот области (схема / ошибка DRC) |\n"
            "| `/pin` | Закрепить поверх KiCad |\n"
            "| `/reload` | Перезагрузить PDF и BOM |\n"
            "| `/lang <код>` | Сменить язык (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Изменить API-ключ Gemini |\n"
            "| `/rutear <placa>` | Разводит недостающее в копии платы |\n"
            "| `/clear` | Очистить консоль |\n"
            "| `/exit` | Закрыть CHIP-555 |"
        ),
        "key_title": "Настройка API-ключа — CHIP-555",
        "key_label": "Вставьте ваш API-ключ Google AI Studio (aistudio.google.com):",
        "btn_cancel": "Отмена",
        "btn_save": "Сохранить",
    },
    "zh": {
        "uploading": "↳ 正在上传数据手册...",
        "ready": "● 工作台就绪",
        "api_error": "● API 错误",
        "alert_detected": "● 检测到警告",
        "analyzing": "↳ 正在分析数据手册...",
        "adding_files": "↳ 正在添加文件...",
        "placeholder": "输入硬件问题，或输入 /help 查看命令...",
        "status_bar": "/help 命令 │ /capture │ /pin{pin} │ /lang │ {n} 个文档 │ 拖放 PDF/CSV 到此处",
        "img_attached": "  ↳ [📷 已附加屏幕截图]",
        "sys_loaded": "已加载数据手册: `{files}`",
        "sys_empty": "暂无 PDF。请将数据手册或 `bom.csv` 拖放到此窗口。",
        "sys_added": "已添加文件",
        "sys_pin_on": "窗口已置顶。",
        "sys_pin_off": "窗口已取消置顶。",
        "sys_unknown_cmd": "未知命令: `{cmd}`。请输入 `/help`。",
        "sys_lang_changed": "语言已切换为 **{name}** (`{code}`)。",
        "sys_lang_usage": "可用语言: {list}\n用法: `/lang zh` 或 `/lang en`",
        "default_img_prompt": "请分析这张截图。你看到了什么？是否存在电路或 PCB 设计错误？",
        "help_title": "● 可用命令",
        "help_table": (
            "| 命令 | 说明 |\n"
            "| :--- | :--- |\n"
            "| `/capture` | 截取屏幕区域（原理图 / DRC 错误） |\n"
            "| `/pin` | 置顶显示在 KiCad 上方 |\n"
            "| `/reload` | 重新加载文件夹中的 PDF 和 BOM |\n"
            "| `/lang <代码>` | 切换语言 (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | 更改 Gemini API 密钥 |\n"
            "| `/rutear <placa>` | 在电路板副本中布线缺失的连接 |\n"
            "| `/clear` | 清空控制台记录 |\n"
            "| `/exit` | 关闭 CHIP-555 |"
        ),
        "key_title": "配置 API 密钥 — CHIP-555",
        "key_label": "粘贴您的 Google AI Studio API 密钥 (aistudio.google.com):",
        "btn_cancel": "取消",
        "btn_save": "保存",
    },
    "ja": {
        "uploading": "↳ データシートをアップロード中...",
        "ready": "● 準備完了",
        "api_error": "● API エラー",
        "alert_detected": "● 警告を検出",
        "analyzing": "↳ データシートを解析中...",
        "adding_files": "↳ ファイルを追加中...",
        "placeholder": "ハードウェアの質問を入力、または /help でコマンド表示...",
        "status_bar": "/help コマンド │ /capture │ /pin{pin} │ /lang │ {n} 件 │ PDF/CSVをドロップ",
        "img_attached": "  ↳ [📷 スクリーンショット添付済み]",
        "sys_loaded": "読み込み済みデータシート: `{files}`",
        "sys_empty": "PDFがありません。データシートや `bom.csv` をこのウィンドウにドロップしてください。",
        "sys_added": "ファイル追加",
        "sys_pin_on": "ウィンドウを最前面に固定しました。",
        "sys_pin_off": "最前面固定を解除しました。",
        "sys_unknown_cmd": "不明なコマンド: `{cmd}`。`/help` を入力してください。",
        "sys_lang_changed": "言語を **{name}** (`{code}`) に変更しました。",
        "sys_lang_usage": "対応言語: {list}\n使い方: `/lang ja` または `/lang en`",
        "default_img_prompt": "このスクリーンショットを解析してください。何が見えますか？回路やPCB設計のエラーはありますか？",
        "help_title": "● 利用可能なコマンド",
        "help_table": (
            "| コマンド | 動作 |\n"
            "| :--- | :--- |\n"
            "| `/capture` | 画面を範囲キャプチャ（回路図 / DRCエラー） |\n"
            "| `/pin` | KiCadの上に最前面固定 |\n"
            "| `/reload` | フォルダのPDFとBOMを再読み込み |\n"
            "| `/lang <コード>` | 言語を変更 (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`) |\n"
            "| `/key` | Gemini APIキーを変更 |\n"
            "| `/rutear <placa>` | 足りない配線を基板のコピーに配線 |\n"
            "| `/clear` | 履歴をクリア |\n"
            "| `/exit` | CHIP-555を終了 |"
        ),
        "key_title": "APIキー設定 — CHIP-555",
        "key_label": "Google AI Studio の APIキーを貼り付けてください (aistudio.google.com):",
        "btn_cancel": "キャンセル",
        "btn_save": "保存",
    },
}


def detectar_idioma_sistema() -> str:
    try:
        loc = (locale.getlocale()[0] or "").lower()
    except Exception:
        loc = ""

    mapa = {
        "es": "es", "spanish": "es",
        "pt": "pt", "portuguese": "pt",
        "fr": "fr", "french": "fr",
        "de": "de", "german": "de",
        "ru": "ru", "russian": "ru",
        "zh": "zh", "chinese": "zh",
        "ja": "ja", "japanese": "ja",
    }
    for clave, codigo in mapa.items():
        if loc.startswith(clave):
            return codigo
    return "en"


def t(clave: str, lang: str = "en", **kwargs) -> str:
    dic = STRINGS.get(lang, STRINGS["en"])
    texto = dic.get(clave, STRINGS["en"].get(clave, clave))
    return texto.format(**kwargs) if kwargs else texto