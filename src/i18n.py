"""Interface languages. Ukrainian is the default, English is the source text.

The code keeps English strings; they are translated where they reach the screen:
widget text/label options, window titles, list headings, message boxes and the
display variables (UIVar). Values that drive logic (device keys, protocol names)
are never translated."""
import re, tkinter as tk

LANGUAGES = {'uk': 'Українська', 'en': 'English'}
DEFAULT = 'uk'
LANG = DEFAULT

def set_language(code):
    global LANG
    LANG = code if code in LANGUAGES else DEFAULT

def plural(n, one, few, many):
    n = abs(int(n)); 
    if n % 10 == 1 and n % 100 != 11: return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14: return few
    return many

def num(text):
    return int(text.replace(',', '').replace('\u202f', '').replace(' ', ''))

UK = {
    # common
    'Cancel': 'Скасувати', 'OK': 'OK', 'Yes': 'Так', 'No': 'Ні', 'Close': 'Закрити', 'Save': 'Зберегти', 'Save and connect': 'Зберегти й підключити',
    'Settings': 'Налаштування', 'Connect': 'Підключити', 'Disconnect': 'Відключити', 'Browse': 'Огляд', 'Refresh': 'Оновити', 'Stop': 'Зупинити',
    'Queue': 'Черга', 'Start': 'Старт', 'Try again': 'Спробувати ще', 'Open settings': 'Відкрити налаштування', 'Details ▸': 'Докладно ▸', 'Details ▾': 'Докладно ▾',
    'More': 'Ще', 'Devices': 'Пристрої', 'Copy files between this computer and devices on the local network.': 'Передавання файлів між цим комп’ютером і пристроями в локальній мережі.', 'Add device': 'Додати пристрій', 'Find devices': 'Знайти пристрої',
    'Device': 'Пристрій', 'Check for updates': 'Перевіряти оновлення', 'When LANward starts, it asks GitHub whether a newer version is out.': 'Під час запуску LANward питає GitHub, чи вийшла новіша версія.', 'Check now': 'Перевірити', 'Download': 'Завантажити', 'Checking…': 'Перевіряю…', 'You have the latest version': 'У вас остання версія', 'Could not check for updates': 'Не вдалося перевірити', 'Device type': 'Тип пристрою', 'Sets the icon and the usual port and login.': 'Визначає значок і стандартні порт та логін.', 'Connection': 'Підключення', 'User': 'Користувач', 'Password': 'Пароль', 'Port': 'Порт', 'Name': 'Назва', 'Folder': 'Тека', 'Size': 'Розмір',
    'Modified': 'Змінено', 'Type': 'Тип', 'IP address': 'IP-адреса', 'Network': 'Мережа', 'Ports': 'Порти', 'Server says': 'Відповідь сервера',
    'Computer': "Комп'ютер", 'Other': 'Інше', 'Language': 'Мова',
    # start page
    'Welcome to LANward': 'Вітаємо в LANward',
    'Copy files to your console or PC over Wi-Fi. No cables and no FTP knowledge needed.': 'Копіюйте файли на консоль або ПК через Wi-Fi. Без кабелів і без знань про FTP.',
    'Start the FTP app on the device': 'Запустіть FTP-програму на пристрої',
    'webMAN on PS3, GoldHEN FTP on PS4, VitaShell on PS Vita, ftpd on Switch / 3DS…': 'webMAN на PS3, GoldHEN FTP на PS4, VitaShell на PS Vita, ftpd на Switch / 3DS…',
    'Use the same network': 'Одна мережа', 'The device and this computer must be on the same Wi-Fi or router.': "Пристрій і цей комп'ютер мають бути в одній Wi-Fi-мережі або на одному роутері.",
    'Add the device': 'Додайте пристрій', 'Then drag files from This PC into the device panel.': 'Потім перетягніть файли з «Цей ПК» у панель пристрою.',
    'Find devices automatically': 'Знайти пристрої автоматично',
    # device dialog
    'Add a device': 'Додати пристрій', 'Connection settings': 'Налаштування підключення',
    'Start the FTP app on your console or PC and keep it on the same Wi-Fi / network as this computer.': "Запустіть FTP-програму на консолі чи ПК і тримайте її в тій самій Wi-Fi-мережі, що й цей комп'ютер.",
    'Find on network': 'Знайти в мережі', 'Optional. Shown in the list on the left.': 'Необов’язково. Показується у списку ліворуч.',
    'Advanced settings': 'Додаткові налаштування', 'Advanced settings  ▸': 'Додаткові налаштування  ▸', '‹  Back to device': '‹  Назад до пристрою',
    'Most devices work without changing anything here.': 'Більшість пристроїв працює без змін тут.',
    'Protocol': 'Протокол', 'Folder on this PC': 'Папка на цьому ПК', 'Start folder on device': 'Початкова папка на пристрої',
    'Text encoding (FTP)': 'Кодування тексту (FTP)', 'Timeout, seconds': 'Тайм-аут, секунд',
    'Passive FTP mode': 'Пасивний режим FTP', 'Recommended. Turn off only if listing folders hangs.': 'Рекомендовано. Вимикайте, лише якщо перелік папок зависає.',
    'Remember password': "Запам'ятати пароль", 'Stored in the Windows credential manager.': 'Зберігається в диспетчері облікових даних Windows.',
    'Connect on start': 'Підключати під час запуску', 'Connect to this device when LANward opens.': 'Підключатися до цього пристрою, коли відкривається LANward.',
    'Reconnect automatically': 'Перепідключатися автоматично', 'Try again after the network drops.': 'Повторювати спробу, коли зникає мережа.',
    'Keep the connection alive': 'Підтримувати з’єднання', 'Send a small check every 45 seconds.': 'Надсилати коротку перевірку кожні 45 секунд.',
    'Enter the IP address of your device, for example 192.168.1.50.': 'Введіть IP-адресу пристрою, наприклад 192.168.1.50.',
    'The IP address cannot contain spaces.': 'IP-адреса не може містити пробілів.', 'Port must be a number from 1 to 65535.': 'Порт — це число від 1 до 65535.',
    'Timeout must be from 1 to 300 seconds (Advanced settings).': 'Тайм-аут має бути від 1 до 300 секунд (Додаткові налаштування).',
    'The port after ":" must be a number.': 'Порт після «:» має бути числом.',
    'System keyring is unavailable. Turn off "Remember password" in Advanced settings.\n': 'Сховище паролів Windows недоступне. Вимкніть «Запам’ятати пароль» у додаткових налаштуваннях.\n',
    'The IP address looks like 192.168.1.50; most FTP apps show it on screen.': 'IP-адреса виглядає як 192.168.1.50; більшість FTP-програм показує її на екрані.',
    'Any FTP server on a PC, e.g. FileZilla Server. Or choose Linux for SSH/SFTP.': 'Будь-який FTP-сервер на ПК, наприклад FileZilla Server. Для SSH/SFTP оберіть Linux.',
    'Use the FTP server of the device that holds your PS1 games.': 'Використайте FTP-сервер пристрою, де лежать ігри PS1.',
    'wLaunchELF / uLaunchELF FTP: usually port 21, no password.': 'wLaunchELF / uLaunchELF FTP: зазвичай порт 21, без пароля.',
    'webMAN MOD or multiMAN: port 21, no password needed.': 'webMAN MOD або multiMAN: порт 21, пароль не потрібен.',
    'GoldHEN FTP: port 2121, no password needed.': 'GoldHEN FTP: порт 2121, пароль не потрібен.',
    'etaHEN / ftpsrv: port 2121 (some payloads use 1337).': 'etaHEN / ftpsrv: порт 2121 (деякі пейлоади використовують 1337).',
    'VitaShell: press SELECT to start FTP. Port 1337.': 'VitaShell: натисніть SELECT, щоб увімкнути FTP. Порт 1337.',
    'PSP FTP homebrew: usually port 21, no password.': 'FTP-homebrew для PSP: зазвичай порт 21, без пароля.',
    'Original Xbox dashboards (XBMC, UnleashX): user xbox / password xbox.': 'Дашборди першого Xbox (XBMC, UnleashX): користувач xbox / пароль xbox.',
    'Aurora / FSD: user xboxftp / password xboxftp.': 'Aurora / FSD: користувач xboxftp / пароль xboxftp.',
    'ftpii: port 21, no password.': 'ftpii: порт 21, без пароля.', 'ftpiiu Everywhere: port 21, no password.': 'ftpiiu Everywhere: порт 21, без пароля.',
    'ftpd: port 5000, no password.': 'ftpd: порт 5000, без пароля.',
    'Use the FTP server of the device that holds your DS files.': 'Використайте FTP-сервер пристрою, де лежать файли DS.',
    'Turn on FTP (or SFTP) in the NAS settings and use your NAS login.': 'Увімкніть FTP (або SFTP) у налаштуваннях NAS і використайте свій логін NAS.',
    'Desktop mode: run "passwd" once, then "sudo systemctl start sshd". User deck.': 'Режим робочого столу: один раз виконайте «passwd», потім «sudo systemctl start sshd». Користувач deck.',
    'SSH / SFTP with your Linux user name and password.': 'SSH / SFTP з вашим ім’ям користувача й паролем Linux.',
    'Enter the address shown by the FTP app on your device.': 'Введіть адресу, яку показує FTP-програма на пристрої.',
    'New connection': 'Нове підключення',
    # file panes
    'This PC': 'Цей ПК', 'New folder': 'Нова папка', 'Not connected': 'Не підключено', 'Connecting…': 'Підключення…', 'Could not connect': 'Не вдалося підключитися',
    'Device is not set up': 'Пристрій не налаштовано', 'This folder is empty': 'Ця папка порожня',
    'Open the settings and enter the IP address of your device.': 'Відкрийте налаштування й введіть IP-адресу пристрою.',
    'Drag files here from the left panel or from Explorer to copy them to the device.': 'Перетягніть сюди файли з лівої панелі або з Провідника, щоб скопіювати їх на пристрій.',
    'Download to this PC': 'Завантажити на цей ПК', 'Send to device': 'Надіслати на пристрій', 'Cut (Ctrl+X)': 'Вирізати (Ctrl+X)', 'Copy (Ctrl+C)': 'Копіювати (Ctrl+C)',
    'Paste (Ctrl+V)': 'Вставити (Ctrl+V)', 'Select all (Ctrl+A)': 'Виділити все (Ctrl+A)', 'Move to folder…': 'Перемістити до папки…', 'Rename (F2)': 'Перейменувати (F2)',
    'Delete (Del)': 'Видалити (Del)', 'New folder (Ctrl+Shift+N)': 'Нова папка (Ctrl+Shift+N)', 'Refresh (F5)': 'Оновити (F5)', 'Open in Explorer': 'Відкрити в Провіднику',
    'Local folder': 'Локальна папка', 'current folder': 'поточна папка',
    # session
    'Disconnected': 'Відключено', 'Available on the network': 'Доступний у мережі', 'Not found on the network': 'Не знайдено в мережі',
    'Device is available': 'Пристрій доступний', 'Connected': 'Підключено', 'No transfers yet': 'Передач ще не було', 'Send to device  →': 'Надіслати на пристрій  →',
    '←  Download to PC': '←  Завантажити на ПК', 'or drag files between the panels': 'або перетягніть файли між панелями', 'not set up': 'не налаштовано',
    'Select files and press Send, or drag them to the other panel.': 'Виберіть файли й натисніть «Надіслати» або перетягніть їх в іншу панель.',
    'Current file': 'Поточний файл', 'Files': 'Файли', 'Completed': 'Готово', 'Remaining': 'Залишилось', 'Transferred': 'Передано', 'Avg. speed': 'Сер. швидкість', 'ETA': 'Залишок часу',
    'Stopping…': 'Зупинка…', 'Busy · wait for the current operation': 'Зайнято · дочекайтеся завершення операції', 'Cancel connect': 'Скасувати підключення',
    'Offline · automatic retries exhausted': 'Офлайн · автоматичні спроби вичерпано', 'Cancel reconnect': 'Скасувати перепідключення',
    'Reading remote folder…': 'Читання папки на пристрої…', 'Counting files and bytes…': 'Підрахунок файлів і розміру…', 'Calculating totals…': 'Підрахунок…',
    'Incomplete scan': 'Неповний підрахунок', 'Unknown total size': 'Загальний розмір невідомий', 'Downloading…': 'Завантаження…', 'Uploading…': 'Надсилання…',
    'Disconnecting…': 'Відключення…', 'Preparing operation…': 'Підготовка операції…', 'Local file operation…': 'Операція з локальними файлами…',
    'Copying on device…': 'Копіювання на пристрої…', 'Moving on device…': 'Переміщення на пристрої…', 'Creating folder…': 'Створення папки…', 'Renaming…': 'Перейменування…',
    'Deleting…': 'Видалення…', 'Checking connection…': 'Перевірка з’єднання…', 'Operation cancelled': 'Операцію скасовано', 'Operation cancelled. Check partial uploads.': 'Операцію скасовано. Перевірте частково надіслані файли.',
    'Transfer completed': 'Передачу завершено', 'Partial operation': 'Операцію виконано частково', 'Operation completed': 'Операцію завершено', 'Connection lost': 'З’єднання втрачено',
    'Disconnected · error': 'Відключено · помилка', 'Connected · operation failed': 'Підключено · операція не вдалася', 'Saved folder unavailable; opened server root': 'Збережена папка недоступна; відкрито корінь сервера',
    'Cancelled; remaining items were not processed.': 'Скасовано; решту елементів не оброблено.', 'Cancelled; check the last item and retry remaining items.': 'Скасовано; перевірте останній елемент і повторіть решту.',
    'Connection lost; remaining items not attempted.': 'З’єднання втрачено; решту елементів не оброблено.',
    'Download': 'Завантажити', 'Send': 'Надіслати', 'Upload': 'Надіслати', 'Upload files': 'Надсилання файлів', 'Copy': 'Копіювати', 'Move': 'Перемістити',
    'Transfer queue': 'Черга передач', 'Operation report': 'Звіт про операцію', 'Errors': 'Помилки', 'Remove selected': 'Прибрати вибране', 'Retry failed': 'Повторити невдалі',
    'Run waiting': 'Запустити очікувані', 'No recorded errors.': 'Помилок не зафіксовано.', 'Active': 'Активне', 'Waiting': 'Очікує', 'Failed': 'Помилка',
    'State': 'Стан', 'Direction': 'Напрямок', 'Items': 'Елементи',
    'Retry job': 'Повторити завдання', 'Retry the failed job?': 'Повторити невдале завдання?',
    'Files that were already copied are not copied again. For the remaining files with existing names:': 'Уже скопійовані файли не копіюються вдруге. Для решти файлів з наявними іменами:',
    'If a file with the same name already exists there:': 'Якщо там уже є файл з таким самим іменем:', 'Replace existing': 'Замінити наявні', 'Skip existing': 'Пропустити наявні',
    'Move to remote folder': 'Перемістити в папку на пристрої', 'Destination folder on this device:': 'Папка призначення на цьому пристрої:', 'Folder name:': 'Назва папки:',
    'Rename': 'Перейменувати', 'New name:': 'Нова назва:', 'Local files': 'Локальні файли', 'Copy on device': 'Копіювання на пристрої', 'Move on device': 'Переміщення на пристрої',
    'Copy via temporary files on this PC? Existing names will not be overwritten.': 'Копіювати через тимчасові файли на цьому ПК? Наявні файли не буде перезаписано.',
    'Cross-device cut is not supported. Copy, verify, then delete the source manually.': 'Вирізання між пристроями не підтримується. Скопіюйте, перевірте й видаліть оригінал вручну.',
    'Cannot copy/move into itself': 'Не можна копіювати чи переміщувати папку саму в себе', 'Same destination': 'Те саме місце призначення', 'Cannot copy into itself': 'Не можна копіювати папку саму в себе',
    'Directory nesting too deep': 'Забагато вкладених папок',
    'Connect to the device and open the destination folder before dropping files.': 'Підключіться до пристрою й відкрийте папку призначення, перш ніж перетягувати файли.',
    'Wait for the folder to open, then drop the files again.': 'Дочекайтеся відкриття папки й перетягніть файли ще раз.',
    'Finish or remove all queued and failed jobs before changing the connection.': 'Завершіть або приберіть усі завдання в черзі та невдалі, перш ніж змінювати підключення.',
    'Busy': 'Зайнято', 'Finish or remove all waiting and failed jobs before closing this tab.': 'Завершіть або приберіть усі очікувані й невдалі завдання, перш ніж закривати пристрій.',
    'Restore tab': 'Відновити пристрій', 'No closed tabs yet.': 'Закритих пристроїв ще немає.', 'Pinned tab': 'Закріплений пристрій', 'Close this pinned connection?': 'Закрити закріплене підключення?',
    'Unpin': 'Відкріпити', 'Pin to top': 'Закріпити вгорі', 'Move up': 'Вище', 'Move down': 'Нижче',
    'Verify SSH host key': 'Перевірка ключа SSH',
    'Transfers or queued/failed jobs exist. Exit anyway? The queue is not saved, and partial remote uploads may remain.': 'Є активні, очікувані чи невдалі передачі. Все одно вийти? Черга не зберігається, на пристрої можуть лишитися недокачані файли.',
    # errors in plain words
    'The device refused the connection: the FTP app is not running or the port is wrong.': 'Пристрій відхилив підключення: FTP-програма не запущена або неправильний порт.',
    'The device did not answer in time.': 'Пристрій не відповів вчасно.', 'This address could not be found.': 'Таку адресу не знайдено.',
    'The user name or password was not accepted.': 'Ім’я користувача або пароль не прийнято.', 'The network or device is unreachable.': 'Мережа або пристрій недоступні.',
    'Choose a file or folder, not a drive root': 'Оберіть файл або папку, а не корінь диска', 'Symbolic links and reparse points are not followed': 'Символьні посилання не обробляються',
    'Not a regular file or folder': 'Це не звичайний файл чи папка', 'Use a local IPv4 network, /24 or smaller': 'Вкажіть локальну мережу IPv4, /24 або менше', 'Enter 1–8 valid ports': 'Введіть від 1 до 8 правильних портів',
    'SSH host key not trusted': 'Ключ SSH не підтверджено', 'Local source changed during transfer': 'Файл на ПК змінився під час передачі',
    'Remote source changed during transfer': 'Файл на пристрої змінився під час передачі', 'Uploaded size does not match source': 'Розмір надісланого файлу не збігається з оригіналом',
    'Downloaded size does not match source': 'Розмір завантаженого файлу не збігається з оригіналом', 'Downloaded size does not match server listing': 'Розмір завантаженого файлу не збігається з даними сервера',
    'Upload size mismatch · restarting file': 'Розмір не збігся · файл надсилається заново', 'Server cannot resume upload · restarting file': 'Сервер не вміє продовжувати · файл надсилається заново',
    'Server cannot resume download · restarting file': 'Сервер не вміє продовжувати · файл завантажується заново', 'Parent directory could not be prepared': 'Не вдалося підготувати батьківську папку',
    # discovery
    'Find devices on your network': 'Пошук пристроїв у мережі',
    'Start the FTP app on your console first. Only your own local network is scanned and nothing is logged into.': 'Спершу запустіть FTP-програму на консолі. Перевіряється лише ваша локальна мережа, вхід ніде не виконується.',
    'Scan settings  ▸': 'Параметри пошуку  ▸', 'Scan settings  ▾': 'Параметри пошуку  ▾', 'Search again': 'Шукати ще раз', 'Use this device': 'Використати цей пристрій',
    'Searching… this takes a few seconds.': 'Пошук… це займе кілька секунд.', 'Nothing found. Is the FTP app running on the device? Is it on the same network?': 'Нічого не знайдено. FTP-програма на пристрої запущена? Він у тій самій мережі?',
    # menus and settings page
    'Add device…  (Ctrl+T)': 'Додати пристрій…  (Ctrl+T)', 'Find devices on the network…': 'Знайти пристрої в мережі…', 'Restore closed tab  (Ctrl+Shift+T)': 'Відновити закритий пристрій  (Ctrl+Shift+T)',
    'Keyboard shortcuts': 'Гарячі клавіші', 'Open log folder': 'Відкрити папку журналів',
    'Interface language': 'Мова інтерфейсу', 'Takes effect after LANward restarts.': 'Застосовується після перезапуску LANward.',
    'Shortcuts for files and devices.': 'Скорочення для файлів і пристроїв.', 'Show': 'Показати', 'Open': 'Відкрити', 'Logs and settings': 'Журнали й налаштування',
    'Restore closed device': 'Відновити закритий пристрій', 'Bring back the last device you closed.': 'Повернути останній закритий пристрій.', 'Restore': 'Відновити',
    'About': 'Про програму', 'Restart now': 'Перезапустити зараз', 'Later': 'Пізніше', 'Language changed': 'Мову змінено',
    'Restart LANward to switch the language.': 'Перезапустіть LANward, щоб змінити мову.',
    'Enter / double-click — open folder, or send / download a file': 'Enter / подвійний клік — відкрити папку або надіслати / завантажити файл',
    'Ctrl+C, Ctrl+X, Ctrl+V — copy, cut, paste': 'Ctrl+C, Ctrl+X, Ctrl+V — копіювати, вирізати, вставити', 'Ctrl+A — select all': 'Ctrl+A — виділити все',
    'F2 — rename': 'F2 — перейменувати', 'Delete — delete': 'Delete — видалити', 'F5 — refresh': 'F5 — оновити', 'Backspace — parent folder': 'Backspace — на рівень вище',
    'Alt+Left / Alt+Right, mouse side buttons — back / forward': 'Alt+← / Alt+→, бічні кнопки миші — назад / вперед', 'Ctrl+Shift+N — new folder': 'Ctrl+Shift+N — нова папка',
    'Ctrl+L — edit the address': 'Ctrl+L — редагувати адресу', 'Ctrl+T — add device': 'Ctrl+T — додати пристрій', 'Ctrl+W — close tab': 'Ctrl+W — закрити пристрій',
    'Ctrl+Shift+T — restore closed tab': 'Ctrl+Shift+T — відновити закритий пристрій',
}

def _items(n):return plural(num(n),'елемент','елементи','елементів')
def _files(n):return plural(num(n),'файл','файли','файлів')

# (pattern, function(match) -> text). Checked in order when there is no exact entry.
PATTERNS = [
    (r'^([\d,\s]+) items$', lambda m: f'{m[1]} {_items(m[1])}'),
    (r'^([\d,\s]+) items · ([\d,\s]+) selected$', lambda m: f'{m[1]} {_items(m[1])} · вибрано {m[2]}'),
    (r'^(Send|Download|Upload) to (.+) · Release to drop$', lambda m: f'{"Завантажити" if m[1]=="Download" else "Надіслати"} в «{tr(m[2])}» · відпустіть, щоб скопіювати'),
    (r'^(Send|Download|Upload) files$', lambda m: 'Завантаження файлів' if m[1] == 'Download' else 'Надсилання файлів'),
    (r'^(Send|Download|Upload) (\d+) item\(s\) to (.*)\?$', lambda m: f'{"Завантажити" if m[1]=="Download" else "Надіслати"} {m[2]} {_items(m[2])} до {m[3]}?'),
    (r'^Trying (.+)\. This can take a few seconds\.$', lambda m: f'Підключення до {m[1]}. Це може тривати кілька секунд.'),
    (r'^(.*)\n\nCheck that the (.+) is on, its FTP app is running, and the IP address and port are correct\.$', lambda m: f'{tr(m[1])}\n\nПеревірте, що {tr_device(m[2])} увімкнено, FTP-програма запущена, а IP-адреса й порт правильні.'),
    (r'^Start the FTP app on (.+), then press Connect\.$', lambda m: f'Запустіть FTP-програму на {tr_device(m[1])}, потім натисніть «Підключити».'),
    (r'^(.+) is on the network\. Press Connect to open its files\.$', lambda m: f'{m[1]} у мережі. Натисніть «Підключити», щоб відкрити файли.'),
    (r'^Reconnecting \((\d+)/(\d+)\)…$', lambda m: f'Перепідключення ({m[1]}/{m[2]})…'),
    (r'^Connect to (.+) first, then send or download files\.$', lambda m: f'Спершу підключіться до {m[1]}, потім надсилайте чи завантажуйте файли.'),
    (r'^Select files or folders in the (left|right) panel first$', lambda m: f'Спершу виберіть файли чи папки в {"лівій" if m[1]=="left" else "правій"} панелі'),
    (r'^Queue \((\d+)\)$', lambda m: f'Черга ({m[1]})'),
    (r'^([\d,\s]+) / ([\d,\s]+) files(.*)$', lambda m: f'{m[1]} / {m[2]} {_files(m[2])}' + tr_tail(m[3])),
    (r'^([\d,\s]+) items$', lambda m: f'{m[1]} {_items(m[1])}'),
    (r'^0 / (\d+) items$', lambda m: f'0 / {m[1]} {_items(m[1])}'),
    (r'^(\d+) issue\(s\) · (.*)$', lambda m: f'Проблем: {m[1]} · {m[2]}'),
    (r'^(\d+) item\(s\) (cut|copied) · Ctrl\+V to paste$', lambda m: f'{m[1]} {_items(m[1])} {"вирізано" if m[2]=="cut" else "скопійовано"} · Ctrl+V, щоб вставити'),
    (r'^(\d+) device\(s\) found\. Select one and press Use\.(.*)$', lambda m: f'Знайдено пристроїв: {m[1]}. Виберіть один і натисніть «Використати».' + (' · зупинено' if m[2] else '')),
    (r'^(.*) · stopped$', lambda m: tr(m[1]) + ' · зупинено'),
    (r'^Moved (\d+) item\(s\) on device$', lambda m: f'Переміщено на пристрої: {m[1]}'),
    (r'^(\d+) / (\d+) items moved/copied · (\d+) processed$', lambda m: f'{m[1]} / {m[2]} переміщено/скопійовано · оброблено {m[3]}'),
    (r'^(\d+)/(\d+) items completed · (\d+) issues$', lambda m: f'{m[1]}/{m[2]} виконано · проблем: {m[3]}'),
    (r'^Incomplete transfer · (\d+) issues$', lambda m: f'Передачу не завершено · проблем: {m[1]}'),
    (r'^Move (\d+) item\(s\) to (.*)\?\nExisting names will not be overwritten\. No file data is transferred to this computer\.$', lambda m: f'Перемістити {m[1]} {_items(m[1])} до {m[2]}?\nНаявні файли не буде перезаписано. Дані не передаються на цей комп’ютер.'),
    (r'^Permanently delete (\d+) item\(s\)\? Selected folders and all their contents will be deleted\.$', lambda m: f'Остаточно видалити {m[1]} {_items(m[1])}? Вибрані папки буде видалено з усім вмістом.'),
    (r'^Connection lost · retry (\d+)/(\d+)$', lambda m: f'З’єднання втрачено · спроба {m[1]}/{m[2]}'),
    (r'^Connection lost; (\d+) remaining entries not attempted\. Retry failed job to continue\.$', lambda m: f'З’єднання втрачено; {m[1]} елементів не оброблено. Повторіть невдале завдання, щоб продовжити.'),
    (r'^(Name|Size|Modified|Type|Port|IP address|Device|Server says)\s*([▲▼↑↓])$', lambda m: f'{tr(m[1])} {m[2]}'),
    (r'^Version (\S+) is available$', lambda m: f'Доступна версія {m[1]}'),
    (r'^New version (\S+)$', lambda m: f'Нова версія {m[1]}'),
    (r'^Version (\S+)$', lambda m: f'Версія {m[1]}'),
    (r'^About (.+)$', lambda m: f'Про {m[1]}'), (r'^Exit (.+)$', lambda m: f'Вихід з {m[1]}'),
    (r'^(.+)\n\nCopy files between this computer and consoles, PCs or NAS on your local network \(FTP, FTPS, SFTP\)\.\n\nSettings: (.*)$', lambda m: f'{m[1]}\n\nКопіювання файлів між цим комп’ютером і консолями, ПК чи NAS у локальній мережі (FTP, FTPS, SFTP).\n\nНалаштування: {m[2]}'),
    (r'^(.*)\n\nCompare this fingerprint with your server before trusting it\. Trust this host key\?$', lambda m: f'{m[1]}\n\nПорівняйте цей відбиток із сервером, перш ніж довіряти. Довіряти цьому ключу?'),
    (r'^Unknown text encoding: (.*)$', lambda m: f'Невідоме кодування: {m[1]}'), (r'^Unsupported address type: (.*)$', lambda m: f'Непідтримуваний тип адреси: {m[1]}'),
    (r'^Symbolic link skipped: (.*)$', lambda m: f'Символьне посилання пропущено: {m[1]}'), (r'^Unsafe or existing destination: (.*)$', lambda m: f'Небезпечне або вже наявне призначення: {m[1]}'),
    (r'^Refresh failed: (.*)$', lambda m: f'Не вдалося оновити: {m[1]}'),
]
PATTERNS = [(re.compile(p, re.S), f) for p, f in PATTERNS]

def tr_device(name):
    name = re.sub(r'^(your|the) ', '', name)
    return {'device': 'пристрій'}.get(name, tr(name))

def tr_tail(tail):
    out = ''
    for part in filter(None, tail.split(' · ')):
        m = re.match(r'^(\d+) (failed|waiting)$', part)
        out += ' · ' + (f'{m[1]} {"з помилкою" if m[2]=="failed" else "очікує"}' if m else tr(part))
    return out

def tr(text):
    """Translate one display string; unknown text is returned unchanged."""
    if LANG == 'en' or not isinstance(text, str) or not text: return text
    hit = UK.get(text)
    if hit is not None: return hit
    if '\n' in text and all(line in UK or not line for line in text.split('\n')):
        return '\n'.join(UK.get(line, line) for line in text.split('\n'))
    for pattern, fn in PATTERNS:
        m = pattern.match(text)
        if m:
            try: return fn(m)
            except (ValueError, TypeError): return text
    return text

class UIVar(tk.StringVar):
    """A StringVar for text shown to the user: values are translated when set."""
    def __init__(self, master=None, value=None, name=None):
        super().__init__(master, tr(value) if value is not None else value, name)
    def set(self, value):
        return super().set(tr(value))

_installed = False
def install():
    """Translate widget text where it reaches Tk. Safe to call once per process."""
    global _installed
    if _installed: return
    _installed = True
    from tkinter import ttk, messagebox
    original_options = tk.Misc._options
    def _options(self, cnf, kw=None):
        if LANG != 'en':
            cnf = tk._cnfmerge((cnf, kw)) if kw else (dict(cnf) if isinstance(cnf, dict) else cnf); kw = None
            if isinstance(cnf, dict):
                for key in ('text', 'label'):
                    if isinstance(cnf.get(key), str): cnf[key] = tr(cnf[key])
        return original_options(self, cnf, kw)
    tk.Misc._options = _options
    original_title = tk.Wm.wm_title
    def wm_title(self, string=None):
        return original_title(self, tr(string) if string is not None else None)
    tk.Wm.wm_title = tk.Wm.title = wm_title
    original_heading = ttk.Treeview.heading
    def heading(self, column, option=None, **kw):
        if isinstance(kw.get('text'), str): kw['text'] = tr(kw['text'])
        return original_heading(self, column, option, **kw)
    ttk.Treeview.heading = heading
    original_show = messagebox._show
    def _show(title=None, message=None, _icon=None, _type=None, **options):
        return original_show(tr(title), tr(message), _icon, _type, **options)
    messagebox._show = _show
