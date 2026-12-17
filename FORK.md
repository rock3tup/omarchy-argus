# Форк Argus (`rock3tup/omarchy-argus`)

Публичный форк [`diegopluna/omarchy-argus`](https://github.com/diegopluna/omarchy-argus) (MIT) для проверяемых обновлений.
Плагин Omarchy `io.github.diegopluna.argus`; имя, id и остальные идентификаторы не изменены.

## Синхронизация с upstream

- Не используйте кнопку GitHub «Sync fork».
- Обновления из `upstream/main` приходят только через workflow `.github/workflows/upstream-sync.yml`
  (ежедневно по расписанию и вручную через `workflow_dispatch`).
- **safe** (помечается `sync:safe` и автоматически сливается только при зелёных classify+test):
  изменённые файлы только в strict allowlist — корневые `*.md` (`README.md`, `CHANGELOG.md`) и
  изображения в `screenshots/**` (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.svg`), включая `old_path` при rename.
- Всё остальное — любые `*.qml`, `*.js`, `sample.sh`, `manifest.json`, `qmldir`, `preview.png`,
  `tests/**`, `.github/**`, зависимости и прочие файлы — получает `sync:review` и остаётся
  открытым PR с отчётом на ручное ревью.
- Риск-сканер добавленных строк — advisory для отчёта, он не расширяет safe-allowlist.
- Конфликты оформляются issue с меткой `sync-conflict` (в теле `upstream-sha` и список
  конфликтных файлов); устаревший PR синхронизации закрывается.
- Дубли PR/issue не создаются; закрытый без merge PR или issue с тем же `upstream-sha`
  автоматически не переоткрывается.

## Установка и обновление

Ставить и обновлять только из этого форка:

```bash
omarchy plugin add https://github.com/rock3tup/omarchy-argus --enable
```

Id плагина остаётся `io.github.diegopluna.argus` (`omarchy plugin update io.github.diegopluna.argus`).
Релизы и теги upstream не используем; унаследованные upstream-теги из форка удалены.
В маркетплейс `plugins.omarchy.org` плагин не подаём.

## Отличия от upstream

- `README.md`: команда установки ведёт на URL форка.
- `FORK.md`: эти правила.
- `tools/fork_sync_classify.py` и `tests/test_fork_sync.py`: классификатор diff синхронизации и тесты.
- `.github/workflows/upstream-sync.yml`: ежедневная синхронизация с upstream (4 job'а с изоляцией
  write-токена; только `github.token`, без PAT и секретов).
- `.github/workflows/test.yml`: actions закреплены по полным SHA, `persist-credentials: false`,
  `permissions: contents: read`.

Поведение плагина не изменено.
