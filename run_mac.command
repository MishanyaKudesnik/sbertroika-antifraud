#!/bin/bash
set -e

cd "$(dirname "$0")"
export MPLCONFIGDIR="$PWD/.matplotlib-cache"
mkdir -p "$MPLCONFIGDIR"

if [ ! -x ".venv/bin/python" ]; then
    echo "Виртуальное окружение не найдено. Создаю заново..."
    bash setup_mac.sh
fi

if ! .venv/bin/python -c "import django, pandas, matplotlib" >/dev/null 2>&1; then
    echo "Окружение найдено, но не подходит для этого компьютера. Пересобираю..."
    bash setup_mac.sh
fi

echo "Запускаю сайт: http://127.0.0.1:8000/"
.venv/bin/python manage.py runserver 127.0.0.1:8000
