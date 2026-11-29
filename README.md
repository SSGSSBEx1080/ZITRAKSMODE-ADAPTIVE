# ZITRAKSMODE-ADAPTIVE

Исходный проект мода для Minecraft Forge 1.19.2 перенесён с Google Диска в ветку `arena/0dfd9ecf-zitraksmode-adaptive`.

## Состояние проекта

- Перенесены конфигурация Gradle и wrapper, Java-исходники, ресурсы и данные мода.
- В `src/main/resources/data/zitraksmode/advancements` находятся 231 файл в 31 подпапке: `00_guest`–`29_sandevistan` и `recipes`. Упомянутые в старом отчёте 19 папок также перенесены. Полная пофайловая сверка всего Drive не проводилась.
- Архив проекта и готовый JAR сохранены в `drive-backup/` через Git LFS; архив разделён на части. Подробнее — в [LARGE_DRIVE_IMPORT.md](LARGE_DRIVE_IMPORT.md).
- Тестовая сборка `./gradlew build` прошла в GitHub Actions. JAR из LFS проверен по размеру, MD5 и целостности ZIP: [результаты проверки](https://github.com/SSGSSBEx1080/ZITRAKSMODE-ADAPTIVE/actions/runs/46309814880).
- Адаптация к другим версиям Minecraft пока не выполнялась.

`run/` содержит локальные игровые данные и добавлен в `.gitignore`; уже отслеживаемые файлы сохраняются. Исторические записи о переносе приведены в [MIGRATION_INVENTORY.md](MIGRATION_INVENTORY.md) и могут описывать прежнее состояние.

**Внимание:** исходный `build.gradle` отключает проверку сертификатов ForgeGradle; учитывайте это перед запуском сборки.
