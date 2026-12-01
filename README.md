# ZITRAKSMODE-ADAPTIVE

Исходный проект мода для Minecraft Forge 1.19.2 перенесён с Google Диска в ветку `arena/0dfd9ecf-zitraksmode-adaptive`.

## Состояние проекта

- Перенесены конфигурация Gradle и wrapper, Java-исходники, ресурсы и данные мода.
- Достижения сверены с папкой на Google Диске: все 231 файл совпадают по путям и содержимому, отсутствующих и лишних файлов нет. Подробности — в [отчёте сверки](inventory/advancement-drive-audit.json). Сверка относится только к достижениям, не ко всему Drive.
- Архив проекта и готовый JAR сохранены в `drive-backup/` через Git LFS; архив разделён на части. Подробнее — в [LARGE_DRIVE_IMPORT.md](LARGE_DRIVE_IMPORT.md).
- Тестовая сборка `./gradlew build` прошла в GitHub Actions. JAR из LFS проверен по размеру, MD5 и целостности ZIP: [результаты проверки](https://github.com/SSGSSBEx1080/ZITRAKSMODE-ADAPTIVE/actions/runs/46309814880).
- Адаптация к другим версиям Minecraft пока не выполнялась.

`run/` содержит локальные игровые данные и добавлен в `.gitignore`; уже отслеживаемые файлы сохраняются. Исторические записи о переносе приведены в [MIGRATION_INVENTORY.md](MIGRATION_INVENTORY.md) и могут описывать прежнее состояние.

**Внимание:** исходный `build.gradle` отключает проверку сертификатов ForgeGradle; учитывайте это перед запуском сборки.
