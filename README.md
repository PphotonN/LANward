# LANward

Закидайте файли з ПК на консоль у домашній мережі — без знань про FTP.
PS3, PS4, PS Vita, Switch, 3DS, Wii U, Xbox, Steam Deck та інші.

![Головне вікно LANward](docs/screenshot-main.png)

## Як почати

1. Завантажте `LANward.exe` з [Releases](https://github.com/PphotonN/LANward/releases) — встановлювати не треба.
2. Запустіть FTP-програму на консолі (наприклад, ftpd, webMAN, VitaShell).
3. У LANward: **Додати пристрій** → виберіть консоль → введіть IP-адресу з її екрана.
4. Перетягніть файли в праву панель.

Далі LANward сам помічає, коли консоль у мережі, і підключається.

<img src="docs/screenshot-add-device.png" alt="Додати пристрій" width="480">

## Можливості

- Перетягування між панелями й з Провідника, черга передач.
- Докачування після обриву Wi-Fi.
- Пошук пристроїв у мережі.
- Українська та англійська мови.

## Поточний стан

Версія 0.16. Код на Python 3.12 (`python localftp.py`), збірка exe — `python build_windows.py`. Історія змін — у [CHANGELOG.md](CHANGELOG.md).
