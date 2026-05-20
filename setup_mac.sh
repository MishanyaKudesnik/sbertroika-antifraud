#!/bin/bash
set -e

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
export MPLCONFIGDIR="$PWD/.matplotlib-cache"
mkdir -p "$MPLCONFIGDIR"

echo "Создаю чистое виртуальное окружение .venv..."
"$PYTHON_BIN" -m venv --clear .venv

echo "Обновляю pip..."
.venv/bin/python -m pip install --upgrade pip

if [ -f requirements.lock.txt ]; then
    echo "Ставлю точные версии библиотек из requirements.lock.txt..."
    .venv/bin/python -m pip install -r requirements.lock.txt
else
    echo "Ставлю библиотеки из requirements.txt..."
    .venv/bin/python -m pip install -r requirements.txt
fi

echo "Готово. Теперь можно запускать ./run_mac.command"
