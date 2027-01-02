"""shared.py <folder of the app being built> [folder of the machines' icons]: what the app takes from the converter as it is, so that both say and show the same:
the machines (order, short names, families, folders, icons), the words already translated, the themes, the font. And the app's own words and line icons, below.
Writes assets/{machines,words,themes}.json, assets/ui.otf, assets/icons/<machine>.webp and res/drawable/i_<name>.xml. MIT, Retro-Recomp."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = HERE.parents[2]
sys.path.insert(0, str(TOP))

from retrorecomp.console_menu import FAMILIES, alphabetical, family, menu_label          # noqa: E402
from retrorecomp.i18n import STRINGS, catalog                                 # noqa: E402
from retrorecomp.languages import LANGUAGES, LANGUAGE_NAMES                   # noqa: E402
from retrorecomp.machine_icon_pins import ICONS                               # noqa: E402
from retrorecomp.systems.lookup import convertible_profiles                   # noqa: E402

# The app's name of a word -> the converter's key: the same words in the same eight languages, never translated twice.
SAME = {
    'favorites': 'front_end_favorites', 'all': 'front_end_all_machines', 'shoot': 'front_end_shoot', 'favorites_empty': 'front_end_favorites_empty',
    'search': 'front_end_search', 'search_hint': 'front_end_search_hint', 'search_none': 'front_end_search_none',
    'play': 'tile_play', 'favorite_add': 'favorite_add', 'favorite_remove': 'favorite_remove', 'rename': 'game_rename', 'rename_title': 'game_rename_title',
    'cover': 'card_choose_cover', 'delete': 'delete_game', 'delete_question': 'front_end_delete_question', 'delete_yes': 'delete_game_confirm',
    'by_played': 'front_end_order_last_played', 'by_title': 'front_end_order_title', 'by_date': 'front_end_order_converted', 'sorted': 'front_end_sorted',
    'never': 'front_end_never_played', 'today': 'front_end_played_today', 'yesterday': 'front_end_played_yesterday', 'days': 'front_end_played_days',
    'back': 'front_end_back', 'actions': 'front_end_actions', 'cancel': 'front_end_cancel', 'ok': 'front_end_ok', 'games': 'games_count', 'game': 'games_count_one',
    'language': 'language', 'close': 'close',
    'systems': 'front_end_consoles', **{f'family_{name}': f'family_{name}' for name in FAMILIES},
}
# The words the PC does not have, in the order of LANGUAGES: en, fr, it, es, de, zh, ja, ru.
OWN = {
    'none': ('No game yet', 'Aucun jeu', 'Ancora nessun gioco', 'Aún no hay juegos', 'Noch kein Spiel', '还没有游戏', 'ゲームはまだありません', 'Игр пока нет'),
    'none_text': ('Your PC converts your games, then sends them here.', 'Ton PC convertit tes jeux, puis les envoie ici.', 'Il tuo PC converte i giochi, poi li invia qui.',
                  'Tu PC convierte tus juegos y luego los envía aquí.', 'Dein PC konvertiert deine Spiele und sendet sie dann hierher.', '电脑转换你的游戏，然后发送到这里。',
                  'PCでゲームを変換し、ここに送ります。', 'Компьютер преобразует игры, затем отправляет их сюда.'),
    'over_home': ('Play over the home screen', 'Jouer par-dessus l’accueil', 'Gioca sopra la schermata Home', 'Jugar sobre la pantalla de inicio', 'Über dem Startbildschirm spielen', '在主屏幕上方游玩',
                  'ホーム画面の上で遊ぶ', 'Играть поверх главного экрана'),
    'to_home': ('Add to the home screen', 'Ajouter à l’écran d’accueil', 'Aggiungi alla schermata Home', 'Añadir a la pantalla de inicio', 'Zum Startbildschirm hinzufügen', '添加到主屏幕',
                'ホーム画面に追加', 'Добавить на главный экран'),
    'sort': ('Sort by', 'Trier par', 'Ordina per', 'Ordenar por', 'Sortieren nach', '排序方式', '並べ替え', 'Сортировка'),
    'delete_note': ('It leaves this phone. Its saves stay, for the day you send it again.', 'Il quitte ce téléphone. Ses sauvegardes restent, pour le jour où tu le renverras.',
                    'Lascia questo telefono. I salvataggi restano, per quando lo invierai di nuovo.', 'Se va de este teléfono. Sus partidas se quedan, para cuando lo envíes de nuevo.',
                    'Es verschwindet von diesem Telefon. Die Spielstände bleiben, falls du es wieder sendest.', '它会从这部手机中删除。存档会保留，供以后再次发送时使用。',
                    'この電話から削除します。セーブは残り、また送れば続きから遊べます。', 'Игра удаляется с телефона. Сохранения остаются — на случай, если отправишь её снова.'),
    'theme': ('Theme', 'Thème', 'Tema', 'Tema', 'Design', '主题', 'テーマ', 'Тема'),
    'theme_pc': ('Same as my PC', 'Comme mon PC', 'Come il mio PC', 'Como mi PC', 'Wie mein PC', '与我的电脑相同', 'マイPCと同じ', 'Как на моём компьютере'),
    'about': ('About', 'À propos', 'Informazioni', 'Acerca de', 'Über', '关于', 'このアプリについて', 'О программе'),
    'about_text': ('Your own games, converted to run by themselves.', 'Tes propres jeux, convertis pour tourner tout seuls.', 'I tuoi giochi, convertiti per funzionare da soli.',
                   'Tus propios juegos, convertidos para funcionar solos.', 'Deine eigenen Spiele, konvertiert, damit sie allein laufen.', '你自己的游戏，转换后可独立运行。',
                   'あなたのゲームを、単体で動くように変換。', 'Твои собственные игры, преобразованные для самостоятельной работы.'),
    'report': ('Report a problem…', 'Signaler un problème…', 'Segnala un problema…', 'Informar de un problema…', 'Problem melden…', '报告问题…', '問題を報告…', 'Сообщить о проблеме…'),
    'report_text': ('This prepares a text: the phone’s model, its Android and what the last game said. Share it where you report, on Discord or GitHub. Nothing leaves by itself.',
                    'Un texte est préparé : le modèle du téléphone, son Android et ce que le dernier jeu a dit. Partage-le là où tu signales, sur Discord ou GitHub. Rien ne part tout seul.',
                    'Viene preparato un testo: il modello del telefono, il suo Android e cosa ha detto l’ultimo gioco. Condividilo dove segnali, su Discord o GitHub. Niente parte da solo.',
                    'Se prepara un texto: el modelo del teléfono, su Android y lo que dijo el último juego. Compártelo donde informes, en Discord o GitHub. Nada sale por sí solo.',
                    'Ein Text wird vorbereitet: das Telefonmodell, sein Android und was das letzte Spiel gemeldet hat. Teile ihn dort, wo du meldest, auf Discord oder GitHub. Nichts wird von selbst gesendet.',
                    '将准备一段文字：手机型号、Android 版本和上一个游戏的信息。请在 Discord 或 GitHub 上报告时分享它。不会自动发送任何内容。',
                    '機種名、Androidのバージョン、最後のゲームの記録を文章にまとめます。DiscordやGitHubで報告するときに共有してください。自動では何も送信されません。',
                    'Готовится текст: модель телефона, версия Android и сообщения последней игры. Поделись им там, где сообщаешь: в Discord или на GitHub. Само ничего не отправляется.'),
    'copy_make': ('Save a copy of my saves', 'Faire une copie de mes sauvegardes', 'Fai una copia dei salvataggi', 'Guardar una copia de mis partidas', 'Kopie meiner Spielstände speichern', '保存存档副本', 'セーブのコピーを保存', 'Сохранить копию сохранений'),
    'copy_back': ('Bring my saves back', 'Récupérer mes sauvegardes', 'Recupera i salvataggi', 'Recuperar mis partidas', 'Meine Spielstände zurückholen', '恢复存档', 'セーブを元に戻す', 'Вернуть сохранения'),
    'copy_wait': ('One moment…', 'Un instant…', 'Un momento…', 'Un momento…', 'Einen Moment…', '请稍候…', 'お待ちください…', 'Подожди немного…'),
    'copy_none': ('No save on this phone yet.', 'Aucune sauvegarde sur ce téléphone.', 'Ancora nessun salvataggio su questo telefono.', 'Aún no hay partidas guardadas en este teléfono.', 'Noch keine Spielstände auf diesem Telefon.', '这部手机上还没有存档。', 'この電話にはまだセーブがありません。', 'На этом телефоне пока нет сохранений.'),
    'copy_done': ('The copy is written and checked', 'La copie est écrite et vérifiée', 'La copia è scritta e verificata', 'La copia está escrita y comprobada', 'Die Kopie ist geschrieben und geprüft', '副本已写入并检查', 'コピーを保存し、確認しました', 'Копия записана и проверена'),
    'copy_done_text': ('It holds your saves, not your games: your PC sends those again.', 'Elle contient tes sauvegardes, pas tes jeux : ton PC les renverra.', 'Contiene i salvataggi, non i giochi: quelli li invia di nuovo il PC.', 'Contiene tus partidas, no tus juegos: esos los envía de nuevo tu PC.',
                       'Sie enthält deine Spielstände, nicht deine Spiele: die sendet dein PC wieder.', '其中只有存档，没有游戏：游戏由电脑重新发送。', 'セーブだけが入っています。ゲームはPCからもう一度送ってください。', 'В ней сохранения, но не игры: их снова отправит компьютер.'),
    'copy_done_disk': ('Holds the disks your Amstrad CPC games saved on: keep this file for yourself.', 'Contient les disquettes où tes jeux Amstrad CPC ont sauvegardé : garde ce fichier pour toi.', 'Contiene i dischi su cui hanno salvato i tuoi giochi Amstrad CPC: tieni questo file per te.',
                       'Contiene los discos en los que guardaron tus juegos de Amstrad CPC: quédate este archivo para ti.', 'Enthält die Disketten, auf denen deine Amstrad-CPC-Spiele gespeichert haben: behalte diese Datei für dich.', '包含 Amstrad CPC 游戏写入存档的磁盘：此文件请仅供自己使用。',
                       'Amstrad CPCのゲームがセーブしたディスクが入っています。このファイルは人に渡さないでください。', 'Здесь диски, на которые сохранялись твои игры Amstrad CPC: храни этот файл только для себя.'),
    'copy_failed': ('The copy was not written. Free some space on this phone, or choose another place.', 'La copie n’a pas été écrite. Libère de la place sur ce téléphone, ou choisis un autre endroit.', 'La copia non è stata scritta. Libera spazio sul telefono o scegli un altro posto.',
                    'La copia no se ha escrito. Libera espacio en este teléfono o elige otro lugar.', 'Die Kopie wurde nicht geschrieben. Schaffe Platz auf diesem Telefon oder wähle einen anderen Ort.', '副本未写入。请在手机上腾出空间，或选择其他位置。',
                    'コピーを保存できませんでした。空き容量を増やすか、別の場所を選んでください。', 'Копия не записана. Освободи место на телефоне или выбери другое место.'),
    'copy_lost': ('The copy was not written. If a copy was there before, it is no longer good: make another one before you remove the app.', 'La copie n’a pas été écrite. Si une copie était déjà là, elle n’est plus bonne : refais-en une avant d’enlever l’app.', 'La copia non è stata scritta. Se lì c’era già una copia, non è più valida: fanne un’altra prima di rimuovere l’app.',
                  'La copia no se ha escrito. Si ya había una copia allí, ya no sirve: haz otra antes de quitar la app.', 'Die Kopie wurde nicht geschrieben. War dort schon eine Kopie, ist sie nicht mehr gut: mach eine neue, bevor du die App entfernst.', '副本未写入。如果那里原有副本，它已失效：移除应用前请重新制作。',
                  'コピーを保存できませんでした。前のコピーがあった場合、それも使えません。アプリを削除する前に、もう一度コピーしてください。', 'Копия не записана. Если там уже была копия, она больше не годится: сделай новую, прежде чем удалять приложение.'),
    'copy_wrong': ('This file is damaged, or is not a copy of saves. Nothing was changed.', 'Ce fichier est abîmé, ou n’est pas une copie de sauvegardes. Rien n’a été changé.', 'Questo file è danneggiato o non è una copia di salvataggi. Nulla è cambiato.', 'Este archivo está dañado o no es una copia de partidas. No se ha cambiado nada.',
                   'Diese Datei ist beschädigt oder keine Kopie von Spielständen. Nichts wurde geändert.', '此文件已损坏，或不是存档副本。未做任何更改。', 'このファイルは壊れているか、セーブのコピーではありません。何も変更していません。', 'Файл повреждён или это не копия сохранений. Ничего не изменено.'),
    'copy_newer': ('This copy was made by a newer version of the app. Nothing was changed.', 'Cette copie vient d’une version plus récente de l’app. Rien n’a été changé.', 'Questa copia viene da una versione più recente dell’app. Nulla è cambiato.', 'Esta copia es de una versión más reciente de la app. No se ha cambiado nada.',
                   'Diese Kopie stammt von einer neueren Version der App. Nichts wurde geändert.', '此副本由更新版本的应用创建。未做任何更改。', 'このコピーは新しいバージョンのアプリで作られました。何も変更していません。', 'Эта копия сделана более новой версией приложения. Ничего не изменено.'),
    'copy_room': ('Not enough free space on this phone. Nothing was changed.', 'Pas assez de place sur ce téléphone. Rien n’a été changé.', 'Spazio insufficiente su questo telefono. Nulla è cambiato.', 'No hay espacio suficiente en este teléfono. No se ha cambiado nada.',
                  'Nicht genug Platz auf diesem Telefon. Nichts wurde geändert.', '手机空间不足。未做任何更改。', 'この電話の空き容量が足りません。何も変更していません。', 'На телефоне мало места. Ничего не изменено.'),
    'copy_unread': ('This file could not be read. Check your connection or the USB stick, then try again.', 'Ce fichier n’a pas pu être lu. Vérifie ta connexion ou la clé USB, puis réessaie.', 'Impossibile leggere questo file. Controlla la connessione o la chiavetta USB, poi riprova.', 'No se ha podido leer este archivo. Comprueba la conexión o la memoria USB y vuelve a intentarlo.',
                    'Diese Datei konnte nicht gelesen werden. Prüfe die Verbindung oder den USB-Stick und versuche es erneut.', '无法读取此文件。请检查网络连接或 U 盘，然后重试。', 'このファイルを読み込めませんでした。接続またはUSBメモリを確認して、もう一度お試しください。', 'Не удалось прочитать файл. Проверь соединение или USB-накопитель и попробуй снова.'),
    'back_question': ('Bring these saves back?', 'Récupérer ces sauvegardes ?', 'Recuperare questi salvataggi?', '¿Recuperar estas partidas?', 'Diese Spielstände zurückholen?', '恢复这些存档？', 'これらのセーブを元に戻しますか？', 'Вернуть эти сохранения?'),
    'back_of': ('Copy of {date}', 'Copie du {date}', 'Copia del {date}', 'Copia del {date}', 'Kopie vom {date}', '副本：{date}', 'コピー：{date}', 'Копия: {date}'),
    'back_new': ('Will come back: {games}', 'Vont revenir : {games}', 'Torneranno: {games}', 'Volverán: {games}', 'Kommen zurück: {games}', '将恢复：{games}', '戻るもの：{games}', 'Вернутся: {games}'),
    'back_waiting': ('Waiting for your PC to send the game: {games}', 'En attente du jeu, que ton PC enverra : {games}', 'In attesa che il PC invii il gioco: {games}', 'A la espera de que tu PC envíe el juego: {games}', 'Warten auf das Spiel von deinem PC: {games}', '等待电脑发送游戏：{games}',
                     'PCからゲームが届くのを待つもの：{games}', 'Ждут, когда компьютер отправит игру: {games}'),
    'back_other': ('Another save is on this phone. Tick what the copy replaces:', 'Une autre sauvegarde est sur ce téléphone. Coche ce que la copie remplace :', 'Su questo telefono c’è un altro salvataggio. Spunta ciò che la copia sostituisce:', 'En este teléfono hay otra partida. Marca lo que la copia reemplaza:',
                   'Auf diesem Telefon ist ein anderer Spielstand. Hake an, was die Kopie ersetzt:', '手机上有不同的存档。勾选要由副本替换的：', 'この電話に別のセーブがあります。コピーで置き換えるものを選んでください：', 'На телефоне другое сохранение. Отметь, что заменить копией:'),
    'back_other_settings': ('Other settings are on this phone. Tick what the copy replaces:', 'D’autres réglages sont sur ce téléphone. Coche ce que la copie remplace :', 'Su questo telefono ci sono altre impostazioni. Spunta ciò che la copia sostituisce:', 'En este teléfono hay otros ajustes. Marca lo que la copia reemplaza:',
                            'Auf diesem Telefon sind andere Einstellungen. Hake an, was die Kopie ersetzt:', '手机上有不同的设置。勾选要由副本替换的：', 'この電話の設定は異なります。コピーで置き換えるものを選んでください：', 'На телефоне другие настройки. Отметь, что заменить копией:'),
    'back_dates': ('Here: {here}\nCopy: {there}', 'Ici : {here}\nCopie : {there}', 'Qui: {here}\nCopia: {there}', 'Aquí: {here}\nCopia: {there}', 'Hier: {here}\nKopie: {there}', '手机：{here}\n副本：{there}', 'この電話：{here}\nコピー：{there}', 'Здесь: {here}\nКопия: {there}'),
    'back_settings': ('Settings of its games', 'Réglages de ses jeux', 'Impostazioni dei suoi giochi', 'Ajustes de sus juegos', 'Einstellungen der Spiele', '其游戏的设置', 'ゲームの設定', 'Настройки её игр'),
    'back_yes': ('Bring back', 'Récupérer', 'Recupera', 'Recuperar', 'Holen', '恢复', '元に戻す', 'Вернуть'),
    'back_same': ('These saves are all on this phone already.', 'Ces sauvegardes sont déjà toutes sur ce téléphone.', 'Questi salvataggi sono già tutti su questo telefono.', 'Estas partidas ya están todas en este teléfono.', 'Diese Spielstände sind schon alle auf diesem Telefon.', '这些存档已全部在手机上。', 'これらのセーブはすべてこの電話にあります。', 'Все эти сохранения уже есть на телефоне.'),
    'back_done': ('Your saves are back', 'Tes sauvegardes sont revenues', 'I tuoi salvataggi sono tornati', 'Tus partidas han vuelto', 'Deine Spielstände sind zurück', '存档已恢复', 'セーブを元に戻しました', 'Сохранения вернулись'),
    'back_done_settings': ('The settings are back', 'Les réglages sont revenus', 'Le impostazioni sono tornate', 'Los ajustes han vuelto', 'Die Einstellungen sind zurück', '设置已恢复', '設定を元に戻しました', 'Настройки вернулись'),
    'back_settings_of': ('Settings: {machines}', 'Réglages : {machines}', 'Impostazioni: {machines}', 'Ajustes: {machines}', 'Einstellungen: {machines}', '设置：{machines}', '設定：{machines}', 'Настройки: {machines}'),
    'back_none': ('Nothing was replaced', 'Rien n’a été remplacé', 'Nulla è stato sostituito', 'No se ha reemplazado nada', 'Nichts wurde ersetzt', '未替换任何内容', '何も置き換えていません', 'Ничего не заменено'),
    'back_kept': ('Kept as they were on this phone: {games}', 'Laissés tels quels sur ce téléphone : {games}', 'Lasciati com’erano su questo telefono: {games}', 'Se quedan como estaban en este teléfono: {games}', 'Auf diesem Telefon unverändert: {games}', '在此手机上保持不变：{games}', 'この電話のまま残したもの：{games}', 'Оставлены как были на телефоне: {games}'),
    'back_failed': ('The saves could not be brought back. Nothing was changed.', 'Les sauvegardes n’ont pas pu être récupérées. Rien n’a été changé.', 'Impossibile recuperare i salvataggi. Nulla è cambiato.', 'No se han podido recuperar las partidas. No se ha cambiado nada.', 'Die Spielstände konnten nicht zurückgeholt werden. Nichts wurde geändert.',
                    '无法恢复存档。未做任何更改。', 'セーブを元に戻せませんでした。何も変更していません。', 'Не удалось вернуть сохранения. Ничего не изменено.'),
    'share': ('Share', 'Partager', 'Condividi', 'Compartir', 'Teilen', '分享', '共有', 'Поделиться'),
    'licences': ('Licences', 'Licences', 'Licenze', 'Licencias', 'Lizenzen', '许可', 'ライセンス', 'Лицензии'),
    'newer': ('This game needs a newer version of the app.', 'Ce jeu demande une version plus récente de l’app.', 'Questo gioco richiede una versione più recente dell’app.', 'Este juego necesita una versión más reciente de la app.',
              'Dieses Spiel braucht eine neuere Version der App.', '此游戏需要更新版本的应用。', 'このゲームには新しいバージョンのアプリが必要です。', 'Этой игре нужна более новая версия приложения.'),
    'free': ('{size} free', '{size} libres', '{size} liberi', '{size} libres', '{size} frei', '剩余 {size}', '空き {size}', 'свободно {size}'),
    'menu': ('Menu', 'Menu', 'Menu', 'Menú', 'Menü', '菜单', 'メニュー', 'Меню'),
    'pc': ('My PC', 'Mon PC', 'Il mio PC', 'Mi PC', 'Mein PC', '我的电脑', 'マイPC', 'Мой компьютер'),
    'pc_games': ('Get games from my PC', 'Recevoir les jeux de mon PC', 'Ricevi i giochi dal PC', 'Recibir juegos de mi PC', 'Spiele von meinem PC holen', '从电脑接收游戏', 'PCからゲームを受け取る', 'Получить игры с компьютера'),
    'pc_number': ('On your PC, open Retro-Recomp, choose « My phone » and type this number.', 'Sur ton PC, ouvre Retro-Recomp, choisis « Mon téléphone » et tape ce numéro.',
                  'Sul PC, apri Retro-Recomp, scegli « Il mio telefono » e scrivi questo numero.', 'En tu PC, abre Retro-Recomp, elige « Mi teléfono » y escribe este número.',
                  'Öffne Retro-Recomp auf deinem PC, wähle « Mein Telefon » und gib diese Nummer ein.', '在电脑上打开 Retro-Recomp，选择「我的手机」，输入此号码。',
                  'PCでRetro-Recompを開き、「スマートフォン」を選んで、この番号を入力してください。', 'На компьютере открой Retro-Recomp, выбери « Мой телефон » и введи этот номер.'),
    'pc_wait': ('Looking for your PC. Open Retro-Recomp on it, with « My phone » turned on.', 'Je cherche ton PC. Ouvre Retro-Recomp dessus, avec « Mon téléphone » activé.', 'Cerco il PC. Apri Retro-Recomp sul PC, con « Il mio telefono » attivo.',
                'Buscando tu PC. Abre Retro-Recomp en él, con « Mi teléfono » activado.', 'Dein PC wird gesucht. Öffne dort Retro-Recomp und schalte « Mein Telefon » ein.', '正在寻找电脑。请在电脑上打开 Retro-Recomp，并开启「我的手机」。',
                'PCを探しています。PCでRetro-Recompを開き、「スマートフォン」をオンにしてください。', 'Поиск компьютера. Открой на нём Retro-Recomp и включи « Мой телефон ».'),
    'pc_ready': ('ready', 'prêt', 'pronto', 'listo', 'bereit', '已就绪', '準備完了', 'готово'),
    'pc_wifi': ('Connect this phone to your home Wi-Fi.', 'Connecte ce téléphone au Wi-Fi de la maison.', 'Collega questo telefono al Wi-Fi di casa.', 'Conecta este teléfono al Wi-Fi de casa.',
                'Verbinde dieses Telefon mit deinem WLAN.', '请将手机连接到家中的 Wi-Fi。', 'スマートフォンを自宅のWi-Fiに接続してください。', 'Подключи телефон к домашнему Wi-Fi.'),
    'pc_address': ('Not found? The address of this phone: {address}', 'Introuvable ? L’adresse de ce téléphone : {address}', 'Non trovato? Indirizzo di questo telefono: {address}', '¿No aparece? Dirección de este teléfono: {address}',
                   'Nicht gefunden? Adresse dieses Telefons: {address}', '找不到？此手机的地址：{address}', '見つからない場合のアドレス：{address}', 'Не найден? Адрес этого телефона: {address}'),
    'pc_other': ('Connect another PC', 'Connecter un autre PC', 'Collega un altro PC', 'Conectar otro PC', 'Anderen PC verbinden', '连接另一台电脑', '別のPCを接続', 'Подключить другой компьютер'),
    'pc_forget': ('Forget my PCs', 'Oublier mes PC', 'Dimentica i miei PC', 'Olvidar mis PC', 'Meine PCs vergessen', '忘记我的电脑', '登録したPCを削除', 'Забыть мои ПК'),
    'pc_refused': ('This phone does not let Retro-Recomp use the network. Allow it in the settings of the app (mobile data and Wi-Fi), then try again.',
                   'Ce téléphone interdit le réseau à Retro-Recomp. Autorise-le dans les réglages de l’app (données mobiles et Wi-Fi), puis réessaie.',
                   'Questo telefono non lascia usare la rete a Retro-Recomp. Consentila nelle impostazioni dell’app (dati mobili e Wi-Fi), poi riprova.',
                   'Este teléfono no deja a Retro-Recomp usar la red. Permítelo en los ajustes de la app (datos móviles y Wi-Fi) y vuelve a intentarlo.',
                   'Dieses Telefon lässt Retro-Recomp nicht ins Netz. Erlaube es in den Einstellungen der App (mobile Daten und WLAN) und versuche es erneut.',
                   '此手机不允许 Retro-Recomp 使用网络。请在应用设置（移动数据和 Wi-Fi）中允许，然后重试。',
                   'このスマートフォンではRetro-Recompのネットワーク利用が許可されていません。アプリの設定（モバイルデータとWi-Fi）で許可してから、もう一度お試しください。',
                   'Телефон не пускает Retro-Recomp в сеть. Разреши это в настройках приложения (мобильный интернет и Wi-Fi) и попробуй снова.'),
    'pc_settings': ('Settings', 'Réglages', 'Impostazioni', 'Ajustes', 'Einstellungen', '设置', '設定', 'Настройки'),
    'pc_new': ('New', 'Nouveau', 'Nuovo', 'Nuevo', 'Neu', '新', '新規', 'Новая'), 'pc_update': ('Update', 'Mise à jour', 'Aggiornamento', 'Actualización', 'Update', '更新', '更新', 'Обновление'),
    'pc_all': ('All ({count})', 'Tous ({count})', 'Tutti ({count})', 'Todos ({count})', 'Alle ({count})', '全部（{count}）', 'すべて（{count}）', 'Все ({count})'),
    'pc_same': ('{count} up to date', '{count} à jour', '{count} aggiornati', '{count} al día', '{count} aktuell', '{count} 个已是最新', '最新：{count}', 'актуальных: {count}'),
    'pc_later': ('{count} not on Android yet', '{count} pas encore sur Android', '{count} non ancora su Android', '{count} aún no en Android', '{count} noch nicht auf Android', '{count} 个暂不支持 Android', 'Android未対応：{count}', 'пока нет на Android: {count}'),
    'pc_none': ('Everything is up to date.', 'Tout est à jour.', 'È tutto aggiornato.', 'Todo está al día.', 'Alles ist aktuell.', '全部都是最新的。', 'すべて最新です。', 'Всё обновлено.'),
    'pc_get': ('Get {count} games', 'Recevoir {count} jeux', 'Ricevi {count} giochi', 'Recibir {count} juegos', '{count} Spiele holen', '接收 {count} 个游戏', '{count}本を受け取る', 'Получить игры: {count}'),
    'pc_get_one': ('Get {count} game', 'Recevoir {count} jeu', 'Ricevi {count} gioco', 'Recibir {count} juego', '{count} Spiel holen', '接收 {count} 个游戏', '{count}本を受け取る', 'Получить игры: {count}'),
    'pc_step': ('Game {number} of {count}', 'Jeu {number} sur {count}', 'Gioco {number} di {count}', 'Juego {number} de {count}', 'Spiel {number} von {count}', '第 {number} 个，共 {count} 个', '{number} / {count}', 'Игра {number} из {count}'),
    'pc_step0': ('your PC is converting it', 'ton PC le convertit', 'il PC lo converte', 'tu PC lo convierte', 'dein PC konvertiert es', '电脑正在转换', 'PCで変換中', 'компьютер конвертирует её'),
    'pc_step1': ('your PC is checking it', 'ton PC le vérifie', 'il PC lo controlla', 'tu PC lo comprueba', 'dein PC prüft es', '电脑正在检查', 'PCで確認中', 'компьютер проверяет её'),
    'pc_step2': ('your PC is building it for Android', 'ton PC le fabrique pour Android', 'il PC lo prepara per Android', 'tu PC lo prepara para Android', 'dein PC baut es für Android', '电脑正在为 Android 构建', 'PCでAndroid用に作成中', 'компьютер собирает её для Android'),
    'pc_coming': ('it is coming', 'il arrive', 'in arrivo', 'está llegando', 'wird übertragen', '正在传输', '受信中', 'передаётся'),
    'stop': ('Stop', 'Arrêter', 'Ferma', 'Parar', 'Stopp', '停止', '停止', 'Стоп'),
    'pc_lost': ('Connection lost', 'Connexion perdue', 'Connessione persa', 'Conexión perdida', 'Verbindung verloren', '连接中断', '接続が切れました', 'Соединение потеряно'),
    'pc_lost_text': ('Received: {count}. The rest goes on when your PC is back.', 'Reçus : {count}. Le reste reprend quand ton PC revient.', 'Ricevuti: {count}. Il resto continua quando torna il PC.', 'Recibidos: {count}. El resto sigue cuando vuelva tu PC.',
                     'Empfangen: {count}. Der Rest folgt, wenn dein PC wieder da ist.', '已接收：{count}。电脑恢复后会继续。', '受信済み：{count}。PCが戻ると続きます。', 'Получено: {count}. Остальное продолжится, когда компьютер вернётся.'),
    'pc_again': ('Try again', 'Réessayer', 'Riprova', 'Reintentar', 'Erneut', '重试', '再試行', 'Повторить'), 'pc_not_now': ('Not now', 'Plus tard', 'Più tardi', 'Más tarde', 'Später', '以后再说', 'あとで', 'Позже'),
    'pc_done': ('{count} games received', '{count} jeux reçus', '{count} giochi ricevuti', '{count} juegos recibidos', '{count} Spiele empfangen', '已接收 {count} 个游戏', '{count}本を受信しました', 'Получено игр: {count}'),
    'pc_done_one': ('{count} game received', '{count} jeu reçu', '{count} gioco ricevuto', '{count} juego recibido', '{count} Spiel empfangen', '已接收 {count} 个游戏', '{count}本を受信しました', 'Получено игр: {count}'),
    'pc_failed': ('Not made: {titles}', 'Pas préparés : {titles}', 'Non preparati: {titles}', 'No preparados: {titles}', 'Nicht erstellt: {titles}', '未能制作：{titles}', '作成できませんでした：{titles}', 'Не удалось: {titles}'),
    'busy': ('The last game is still closing. Try again in a moment.', 'Le jeu précédent se ferme encore. Réessaie dans un instant.', 'Il gioco precedente si sta ancora chiudendo. Riprova tra poco.',
             'El juego anterior aún se está cerrando. Prueba de nuevo en un momento.', 'Das letzte Spiel wird noch beendet. Versuch es gleich noch einmal.', '上一个游戏仍在关闭，请稍后再试。',
             '前のゲームを終了中です。少し待ってからもう一度お試しください。', 'Предыдущая игра ещё закрывается. Попробуй чуть позже.'),
    'bad_picture': ('This picture cannot be read.', 'Cette image est illisible.', 'Questa immagine non è leggibile.', 'No se puede leer esta imagen.', 'Dieses Bild ist nicht lesbar.',
                    '无法读取这张图片。', 'この画像は読み込めません。', 'Не удалось прочитать это изображение.'),
}
circle = lambda x, y, r: f'M{x - r},{y}a{r},{r} 0 1,0 {2 * r},0a{r},{r} 0 1,0 {-2 * r},0'
STAR = 'M12,3.6l2.6,5.4 5.9,0.8 -4.3,4.1 1.1,5.9L12,17l-5.3,2.8 1.1,-5.9L3.5,9.8l5.9,-0.8z'
# name: (path on a square of 24, filled or drawn as a line)
LINES = {
    'search': (circle(10.5, 10.5, 6) + 'M15,15l5.5,5.5', False), 'menu': ('M4,7h16M4,12h16M4,17h16', False), 'star': (STAR, True), 'back': ('M14.5,5l-7,7 7,7', False),
    'play': ('M7,4.5l12,7.5 -12,7.5z', True), 'over': ('M10,8V4h9.500v11h-3M4,11.500h12v8H4zM7.500,15.500h0.1M12.500,15.500h0.1', False), 'put': ('M4,4h6v6H4zM14,4h6v6h-6zM4,14h6v6H4zM17,14v6M14,17h6', False), 'trash': ('M4.5,7h15M9.5,7V4.5h5V7M6.5,7l1,13h9l1,-13M10,10.5v6M14,10.5v6', False),
    'sort': ('M7,5v14M4,16l3,3 3,-3M13,7h7M13,12h5M13,17h3', False), 'pen': ('M5,19l1,-4L16,5l3,3L9,18z', False),
    'picture': ('M4,5h16v14H4zM4,16l5,-5 4,4 2.5,-2.5L20,17M15,9h0.5', False), 'info': (circle(12, 12, 8.5) + 'M12,11v5.5M12,7.6v0.4', False),
    'globe': (circle(12, 12, 8.5) + 'M3.5,12h17M12,3.5c3.2,3 3.2,14 0,17M12,3.5c-3.2,3 -3.2,14 0,17', False),
    'theme': ('M12,3.5a8.5,8.5 0 1,0 0,17c1.6,0 2,-1.2 1.4,-2.3c-0.8,-1.5 0.2,-2.7 1.8,-2.7h2.3c2,0 3,-1.4 3,-3.3C20.500,7.2 16.7,3.5 12,3.5zM7.500,11.500h0.1M10.5,7.600h0.1M15,8h0.1', False),
    'sync': ('M19.5,11a7.6,7.6 0 0,0 -13.6,-3.6M4.5,13a7.6,7.6 0 0,0 13.6,3.6M5.4,3.6v4.1h4.1M18.6,20.4v-4.1h-4.1', False), 'pc': ('M3.5,5h17v11h-17zM12,16v3.500M8,19.5h8', False),
    'out': ('M12,4v10.500M8,10.500l4,4l4,-4M4.5,15.500v4h15v-4', False), 'in': ('M12,14.500V4M8,8l4,-4l4,4M4.5,15.500v4h15v-4', False),
    'up': ('M7,14.500l5,-5l5,5', False), 'down': ('M7,9.500l5,5l5,-5', False),
    'page': ('M6,3.500h8.500l4,4v13H6zM14,3.500v4.500h4.500M9,12h6.500M9,15.500h6.500', False), 'box': ('M5,5h14v14h-14z', False), 'boxed': ('M5,5h14v14h-14zM8,12.2l3,3 5,-6', False),
    'all': ('M4,4h6v6H4zM14,4h6v6h-6zM4,14h6v6H4zM14,14h6v6h-6z', False), 'shoot': (circle(12, 12, 6) + 'M12,2v6M12,16v6M2,12h6M16,12h6', False),
    'close': ('M6,6l12,12M18,6L6,18', False), 'check': ('M5,12.5l4.5,4.5L19,7.5', False), 'none': ('M0,0', False),
}


def flowing(text: str) -> str:
    """A licence written for 80 columns, for a phone's: the lines of one paragraph are joined, no word is changed."""
    out = []
    for line in text.splitlines():
        line = line.strip().removeprefix('# ').removeprefix('## ')
        apart = not line or not out or not out[-1] or re.match(r'[*(]|\d+[.)] |-{3}|(?:All rights|Copyright|Source|Developed|Permission is hereby)', line) or re.match('-{3}|All rights|Copyright.*[a-zA-Z>)]$', out[-1])
        if apart:
            out.append(line)
        else:
            out[-1] += ' ' + line
    return '\n'.join(out)


def said(key: str, code: str) -> str:
    """The converter's text as it is written, its {places} kept for the app to fill (i18n.tr fills them)."""
    english, french = STRINGS[key]
    return english if code == 'en' else french if code == 'fr' else catalog(code)['ui'][key]


def themes() -> list[dict]:
    """The window's presets (gui/src/theme.rs), the 18 colours by their names there."""
    text = (TOP / 'gui/src/theme.rs').read_text(encoding='utf-8')
    fields = re.findall(r'^    pub (\w+): Rgb,', text, re.M)[:18]
    found = re.findall(r'\("(\w+)", \[([^\]]*)\]\)', text[text.index('const PRESETS'):])
    out = [dict(zip(fields, (int(c, 16) for c in re.findall(r'0x([0-9a-fA-F]{6})', colours)), strict=True), name=name) for name, colours in found]
    if len(out) < 10 or fields[0] != 'background':
        raise SystemExit('gui/src/theme.rs is not read as before')
    return out


def main(folder: Path, icons: Path | None) -> None:
    from PIL import Image
    assets, drawn = folder / 'assets', folder / 'res/drawable'
    (assets / 'icons').mkdir(parents=True, exist_ok=True)
    drawn.mkdir(parents=True, exist_ok=True)
    looks = themes()
    words = {code: {name: said(key, code) for name, key in SAME.items()} | {name: texts[i] for name, texts in OWN.items()} | {f"theme_{t['name']}": said(f"theme_{t['name']}", code) for t in looks}
             for i, code in enumerate(LANGUAGES)}
    machines, missing = [], []
    for profile in alphabetical(convertible_profiles()):
        name, digest = ICONS.get(profile.id, ('', ''))
        path = icons / name if icons and name else None
        has = bool(path and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest)
        if has:
            with Image.open(path) as picture:
                picture = picture.convert('RGBA')
                picture.thumbnail((320, 320), Image.LANCZOS)
                picture.save(assets / 'icons' / f'{profile.id}.webp', quality=88)
        else:
            missing.append(profile.id)
        machines.append({'id': profile.id, 'folder': profile.export_folder, 'family': family(profile), 'icon': has,
                         'label': {code: menu_label(profile, code) for code in LANGUAGES} if menu_label(profile, 'fr') != menu_label(profile, 'en') else menu_label(profile, 'en')})
    save = lambda name, value: (assets / name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8', newline='\n')
    save('machines.json', machines)
    save('themes.json', looks)
    save('words.json', {'languages': dict(zip(LANGUAGES, LANGUAGE_NAMES)), 'words': words})
    shutil.copyfile(TOP / 'assets/RetroRecomp-UI-JP.otf', assets / 'ui.otf')
    texts = [(title, (TOP / name).read_text(encoding='utf-8').strip()) for title, name in (
        ('Retro-Recomp, and the machines’ icons', 'LICENSE'), ('SDL2', 'licenses/SDL2.md'), ('Android and SDL2, parts of others', 'licenses/android.md'), ('Font', 'licenses/Noto.md'))]
    page = 'Every game holds the notices of its own machine\'s engine as well.\n\n' + '\n\n\n'.join(f'{title.upper()}\n\n{flowing(text)}' for title, text in texts)
    (assets / 'licences.txt').write_text(page + '\n', encoding='utf-8', newline='\n')
    with Image.open(TOP / 'assets/Retro-Recomp-cartridge-256.png') as picture:           # a machine without an icon, and a phone without a game
        picture.convert('RGBA').save(assets / 'icon.webp', quality=90)
    for name, (path, filled) in LINES.items():
        how = 'android:fillColor="#fff"' if filled else 'android:strokeColor="#fff" android:strokeWidth="1.8" android:strokeLineCap="round" android:strokeLineJoin="round"'
        (drawn / f'i_{name}.xml').write_text('<?xml version="1.0" encoding="utf-8"?><vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" '
                                            f'android:viewportWidth="24" android:viewportHeight="24"><path android:pathData="{path}" {how}/></vector>\n', encoding='utf-8', newline='\n')
    print(f"{len(machines)} machines, {len(looks)} themes, {len(words['en'])} words in {len(words)} languages; no icon for: {', '.join(missing) or 'none'}")


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None)
