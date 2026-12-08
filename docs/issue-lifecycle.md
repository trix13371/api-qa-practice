# Требование, дефект и новая перепроверка в GitHub Issues

Это учебный процесс на собственном Task API, а не работа с коммерческой командой. Роли разработчика и QA в этом цикле не выдаются за разных людей.

| Запись | Смысл |
| --- | --- |
| [Требование R-TASK, #2](https://github.com/trix13371/api-qa-practice/issues/2) | Запрет U+0000 и неизменность сохранённых задач при отказе |
| [Исторический BUG-001, #3](https://github.com/trix13371/api-qa-practice/issues/3) | Исторические HTTP 500, разбор Python/SQLite и ссылка на уже существующее исправление |
| [Execution, #4](https://github.com/trix13371/api-qa-practice/issues/4) | Свежие HTTP/SQL/Schema результаты, точный коммит, JUnit/HTML и CI |

Исправленная версия вошла в [3dabd2a](https://github.com/trix13371/api-qa-practice/commit/3dabd2a), до открытия этих Issues. Эта запись не объявляет новую дату обнаружения или новое исправление. Исторический сбой не был искусственно внедрён ради портфолио; исходный журнал сохранён в [баг-репорте](bug-report-001.md).

Новый цикл: Planned → In verification → Verified → Closed только после свежего прогона и просмотра доказательств. Текущий статус берётся из самих Issues. Существующее требование привязано к конкретным POST/PATCH-проверкам в tests/test_workflows.py и к [новому контрактному набору](response-contracts.md). Автоматическая перепроверка выполняется агентом, не считается личным ручным прогоном владельца.

```bash
python -m pytest -q tests/test_workflows.py -k "invalid_titles or rejected_patch" --junitxml=reports/bug-001-retest.xml
python -m pytest -q tests/test_response_contracts.py --junitxml=reports/contracts.xml
```

Связанный текущий дефект инфраструктуры EspoCRM проходит отдельный реальный цикл: [Issue #2](https://github.com/trix13371/espocrm-qa-portfolio/issues/2) → [fix PR #3](https://github.com/trix13371/espocrm-qa-portfolio/pull/3) → проверка полученных CI-вложений. Он не переименован в баг продукта CRM.
