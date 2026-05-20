# СберТройка | Антифрод-анализ транзакций

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.0-092E20?style=flat&logo=django&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.2-150458?style=flat&logo=pandas&logoColor=white)
![Status](https://img.shields.io/badge/статус-готов-brightgreen?style=flat)

Веб-система для автоматического выявления фрода в транзакциях транспортных карт СберТройка.
Загружаешь файлы выгрузки — получаешь полный отчёт с подозрительными картами, маршрутами и терминалами.

---

## Результаты на реальных данных

Анализ 6 файлов транзакций за период 09.05.2023 – 14.05.2023:

| Метрика | Значение |
|---------|---------|
| Всего транзакций | **489 828** |
| Уникальных карт | **82 916** |
| Подозрительных карт | **6 845 (8.3%)** |
| Уровень риска | **Высокий** |
| Активных правил | **7 адаптивных фильтров** |
| Доля бесплатных поездок | **4.5%** |

---

## Что делает система

- Принимает файлы транзакций (CSV, Excel, ZIP) за период до месяца
- Анализирует поведение каждой карты по адаптивным правилам
- Выявляет: ночную активность школьных льгот, всплески за 5 минут, аномальную частоту поездок, быструю смену маршрутов
- Рассчитывает пороги **отдельно по каждому региону** на основе реального распределения данных (98-й процентиль и Q75 + 3×IQR)
- Формирует интерактивный дашборд и PDF-отчёт
- Ранжирует подозрительные маршруты и терминалы по риск-скору

---

## Скриншоты

### Главная — загрузка файлов и правила выявления аномалий
![Загрузка](screenshots/01_mishukov_upload_rules.png)

### Дашборд — общая сводка, интерактивная карта риска, графики
![Дашборд](screenshots/02_mishukov_dashboard_overview.png)

### Топ подозрительных карт с детальным разбором
![Карты](screenshots/03_mishukov_suspicious_cards.png)

### Маршруты с высокой долей подозрительных операций
![Маршруты](screenshots/04_mishukov_suspicious_routes.png)

### Терминалы, требующие проверки (риск-скор)
![Терминалы](screenshots/05_mishukov_suspicious_terminals.png)

### Адаптивные правила и региональные пороги
![Правила](screenshots/06_mishukov_rules_thresholds.png)

### Экспорт: PDF-отчёты, CSV и JSON для BI-инструментов
![Экспорт](screenshots/07_mishukov_export_panel.png)


---

## Стек

| Компонент | Технология |
|-----------|-----------|
| Веб-фреймворк | Django 6.0 |
| Аналитический движок | Python, pandas, OOP |
| Визуализация | matplotlib |
| Форматы данных | CSV, Excel (xlsx/xls/xlsb/ods), ZIP |
| Отчёты | PDF (matplotlib) |
| База | SQLite |

---

## Архитектура

```
sbertroika-antifraud/
├── src/
│   ├── mishukov_behavior_oop.py   # аналитический движок (3300+ строк)
│   ├── manage.py
│   ├── fleet/                      # Django-приложение дашборда
│   │   ├── views.py                # логика обработки и формирования контекста
│   │   ├── models.py
│   │   ├── templates/
│   │   └── static/
│   └── sbertroika_antifraud/       # настройки Django
├── requirements.txt
├── run_mac.command                 # запуск одним кликом на macOS
├── run_windows.bat
└── screenshots/                   # 7 скриншотов работающей системы
```

---

## Запуск

**macOS** — двойной клик на `run_mac.command`, затем открыть `http://127.0.0.1:8000/`

**Windows** — двойной клик на `run_windows.bat`

**Вручную:**
```bash
git clone https://github.com/MishanyaKudesnik/sbertroika-antifraud.git
cd sbertroika-antifraud
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # заполни SECRET_KEY в .env
python src/manage.py migrate
python src/manage.py runserver
```

### Тестовые данные

В папке `sample_data/` лежат 6 реальных файлов транзакций за период 09–14 мая 2023 (суммарно ~490 000 строк).
После запуска системы загрузи их через интерфейс — получишь полный анализ как на скриншотах выше.

```
sample_data/
├── tran_09052023.xlsx
├── tran_10052023.xlsx
├── tran_11052023.xlsx
├── tran_12052023.xlsx
├── tran_13052023.xlsx
└── tran_14052023.xlsx
```

---

## Как работает движок

`MishukovBehaviorAnalyzer` строит профиль каждой карты и прогоняет через два типа правил:

**Статические** — универсальные паттерны (ночные поездки по школьной льготе).

**Адаптивные** — движок сам вычисляет норму по региону: берёт распределение метрики,
находит границу где нормальное поведение заканчивается (98-й перцентиль или Q75 + 3×IQR)
и применяет её как порог для данного региона.

`DatasetFraudReportBuilder` собирает результаты в PDF и передаёт в Django-дашборд.

---

## Автор

**Михаил Мишуков** | РУТ МИИТ, направление ЦИТП
