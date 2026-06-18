# Песочница для агентов (Agent Sandbox)

Гайд по настройке изолированной Docker-песочницы, в которой AI-агенты запускают
команды (Python, тесты, CLI) **без запроса разрешений** у пользователя. Документ
описывает реализацию в этом проекте и служит шаблоном для развёртывания песочниц
в других проектах.

Сама инфраструктура песочницы (`tools/sandbox/`, `.cursor/cli.json`,
`.cursor/skills/sandbox/`) **машино-зависима и не коммитится** — она в
`.gitignore`. В репозитории остаётся только этот гайд.

## Зачем песочница

| Причина | Что без неё |
| --- | --- |
| **Allowlist Cursor** | В `.cursor/cli.json` разрешён один шаблон `bash tools/sandbox/run.sh:*`. Прямые `python`/`pip`/`pytest` не в списке → подтверждение оператору на каждую команду. Через песочницу агент работает автономно. |
| **Единая среда** | Контейнер фиксирует версию Python и зависимости. Не зависит от того, что установлено на хосте (Windows/WSL). |
| **Изоляция хоста** | Скрипты не «чинят» системный Python и не засоряют хост пакетами. |
| **Доступ к данным** | Внешние данные (выгрузка 1С) монтируются в контейнер отдельным volume, путь к ним — в локальном `sandbox.env`. |

## Архитектура

```mermaid
flowchart LR
  subgraph host [Host WSL / Git Bash]
    runSh["bash tools/sandbox/run.sh"]
    repo["репозиторий проекта"]
    data["репо данных (KPSR_DATA_DIR)"]
  end
  subgraph container [bsl-graph-sandbox]
    ws["/workspace"]
    dmount["/data/kpsr"]
  end
  runSh -->|"docker exec -w /workspace"| container
  repo -->|RW bind| ws
  data -->|RW bind| dmount
```

Обёртка `run.sh` при каждом вызове:

1. Проверяет, запущен ли контейнер (`docker ps`).
2. Если контейнера нет — собирает образ и создаёт контейнер с нужными mount'ами.
3. Если контейнер устарел (нет нужного volume или `host.docker.internal`) —
   пересоздаёт его.
4. Выполняет команду через `docker exec -w /workspace`.

## Реализация в этом проекте

Контейнер `bsl-graph-sandbox`, образ `bsl-graph-sandbox-image`. Два mount'а:
корень репозитория → `/workspace`, репо данных 1С → `/data/kpsr`.

### Типовые команды

```bash
# Установка пакета в editable-режиме (один раз после пересборки контейнера)
bash tools/sandbox/run.sh pip install -e ".[dev]" -q

# Тесты
bash tools/sandbox/run.sh python -m pytest -q

# Генерация Markdown из выгрузки КПСР
bash tools/sandbox/run.sh bsl-graph-to-md \
  --conf /data/kpsr/conf \
  --out /data/kpsr/docs/bsl-graph \
  --clean

# Проверка ссылок
bash tools/sandbox/run.sh bsl-graph-to-md \
  --verify --out /data/kpsr/docs/bsl-graph
```

Путь к данным на хосте задаётся в `tools/sandbox/sandbox.env`:

```bash
KPSR_DATA_DIR="C:/!Pavl0/Работа/КПСР.new/кпср_unf2020.dev.git"
```

## Развёртывание песочницы в новом проекте

### Чеклист

1. Выбери **уникальные** `CONTAINER_NAME` и `IMAGE_NAME` (например, `myproj-sandbox` /
   `myproj-sandbox-image`) — чтобы не конфликтовать с песочницами других проектов.
2. Создай `tools/sandbox/` с файлами `Dockerfile`, `run.sh`, `run.ps1`,
   `requirements.txt` и (если нужны внешние данные) `sandbox.env` — шаблоны ниже.
3. Добавь записи в `.gitignore` (см. ниже).
4. Создай `.cursor/cli.json` с allowlist.
5. Создай `.cursor/skills/sandbox/SKILL.md` с правилами для агентов.
6. Проверь: `bash tools/sandbox/run.sh python --version`.

### `.gitignore`

```gitignore
# Agent sandbox (local, machine-specific)
/tools/sandbox/
/.cursor/cli.json
/.cursor/skills/sandbox/
```

### `tools/sandbox/Dockerfile`

Минимальный образ. Расширяй под нужды проекта (Node, Java и т.п.).

```dockerfile
FROM python:3.11-slim

WORKDIR /workspace

CMD ["tail", "-f", "/dev/null"]
```

### `tools/sandbox/sandbox.env`

Только если нужен дополнительный mount на внешние данные. Иначе файл не нужен.

```bash
# Машино-зависимый путь к внешним данным, монтируется в /data/kpsr
KPSR_DATA_DIR="C:/path/to/data-repo"
```

### `tools/sandbox/run.sh`

Ядро песочницы. Меняй `CONTAINER_NAME`, `IMAGE_NAME`, точку монтирования данных
(`DATA_MOUNT`) и переменную пути под свой проект. Если внешние данные не нужны —
убери блок про `KPSR_DATA_DIR`/`DATA_MOUNT`.

```bash
#!/bin/bash
set -euo pipefail

CONTAINER_NAME="bsl-graph-sandbox"
IMAGE_NAME="bsl-graph-sandbox-image"

SANDBOX_DIR="$(cd "$(dirname "$0")" && pwd)"
WORKSPACE_DIR="$(cd "${SANDBOX_DIR}/../.." && pwd)"

KPSR_DATA_DIR=""
ENV_FILE="${SANDBOX_DIR}/sandbox.env"
if [[ -f "${ENV_FILE}" ]]; then
    # shellcheck disable=SC1090
    source "${ENV_FILE}"
fi
DATA_MOUNT="/data/kpsr"

SANDBOX_EXTRA_HOSTS=(--add-host=host.docker.internal:host-gateway)

# Windows-путь (C:/...) → docker-формат (//c/...)
_to_docker_path() {
    local p="$1"
    if [[ "${p}" =~ ^[A-Za-z]:[/\\] ]]; then
        local drive="${p:0:1}"
        local rest="${p:2}"
        rest="${rest//\\//}"
        echo "/${drive,,}${rest}"
    else
        echo "${p}"
    fi
}

_volume_args() {
    local args=(-v "/${WORKSPACE_DIR}:/workspace")
    if [[ -n "${KPSR_DATA_DIR}" ]]; then
        local data_src
        data_src="$(_to_docker_path "${KPSR_DATA_DIR}")"
        args+=(-v "${data_src}:${DATA_MOUNT}")
    fi
    printf '%s\n' "${args[@]}"
}

_container_is_current() {
    docker inspect "${CONTAINER_NAME}" --format '{{range .HostConfig.ExtraHosts}}{{println .}}{{end}}' 2>/dev/null \
        | grep -q 'host.docker.internal' || return 1
    docker inspect "${CONTAINER_NAME}" --format '{{range .Mounts}}{{println .Destination}}{{end}}' 2>/dev/null \
        | grep -q '^/workspace$' || return 1
    if [[ -n "${KPSR_DATA_DIR}" ]]; then
        docker inspect "${CONTAINER_NAME}" --format '{{range .Mounts}}{{println .Destination}}{{end}}' 2>/dev/null \
            | grep -q "^${DATA_MOUNT}\$" || return 1
    fi
    return 0
}

_recreate_container() {
    docker rm -f "${CONTAINER_NAME}" 2>/dev/null || true
    docker build -t "${IMAGE_NAME}" "${SANDBOX_DIR}"
    local vol_args=()
    while IFS= read -r _a; do vol_args+=("${_a}"); done < <(_volume_args)
    MSYS_NO_PATHCONV=1 docker run -d --name "${CONTAINER_NAME}" \
        "${SANDBOX_EXTRA_HOSTS[@]}" \
        "${vol_args[@]}" \
        "${IMAGE_NAME}" > /dev/null
}

if ! docker ps --format '{{.Names}}' | grep -Eq "^${CONTAINER_NAME}\$"; then
    if docker ps -a --format '{{.Names}}' | grep -Eq "^${CONTAINER_NAME}\$"; then
        if _container_is_current; then
            docker start "${CONTAINER_NAME}" > /dev/null
        else
            _recreate_container
        fi
    else
        _recreate_container
    fi
elif ! _container_is_current; then
    _recreate_container
fi

MSYS_NO_PATHCONV=1 docker exec -w /workspace "${CONTAINER_NAME}" "$@"
```

### `.cursor/cli.json`

Ключ к автономии: Cursor выполняет без подтверждения только команды через `run.sh`.

```json
{
  "permissions": {
    "allow": [
      "Bash(bash tools/sandbox/run.sh:*)",
      "Shell(bash tools/sandbox/run.sh:*)"
    ],
    "deny": []
  }
}
```

### `.cursor/skills/sandbox/SKILL.md`

Навык с правилами для агентов: всегда `bash tools/sandbox/run.sh`, запрет
`python`/`pip` на хосте, перечень типовых команд проекта, точки монтирования.

## Дополнительные data-mount'ы

Чтобы прокинуть в песочницу внешний каталог (как репо данных 1С здесь):

1. Задай путь хоста в `tools/sandbox/sandbox.env` (машино-зависимо, не коммитится).
2. В `run.sh` добавь второй `-v` в `_volume_args` и проверку его наличия в
   `_container_is_current` (чтобы при смене пути контейнер пересоздавался).
3. После смены пути пересоздай контейнер: `docker rm -f <container>`.

## Правила для агентов

- **Self-check перед bash:** если команда содержит `python`, `python3`, `py`,
  `pip`, `pytest` без префикса `bash tools/sandbox/run.sh` — остановись и перепиши.
- **Не вызывай** `docker exec` напрямую — только через обёртку.
- **Автономность разрешена:** запуск через песочницу не требует подтверждения.
- **`git` в контейнере нет** — git-операции на хосте.
- **RW-доступ** к файлам проекта и данным: деструктивные операции — только если
  изменения откатываются через Git.

## Диагностика

| Симптом | Причина | Действие |
| --- | --- | --- |
| Запрос разрешения на `python`/`pip` | Команда без обёртки | Запускай через `bash tools/sandbox/run.sh …` |
| `ModuleNotFoundError` | Пакет не установлен | `bash tools/sandbox/run.sh pip install <пакет>` (без спроса) |
| `docker: command not found` | Docker выключен | Сообщить пользователю |
| `/workspace` указывает на `C:/Program Files/Git/...` | MSYS конвертирует путь | Уже учтено через `MSYS_NO_PATHCONV=1` |
| Контейнер не видит новый путь данных | Контейнер создан со старым mount | `docker rm -f <container>`, затем любой `run.sh` |
| Кириллица/пробелы в пути на хосте | Особенности bind-mount Windows | Путь в `sandbox.env` в кавычках; `_to_docker_path` нормализует диск |

### Пересборка с нуля

```bash
docker rm -f bsl-graph-sandbox
bash tools/sandbox/run.sh python --version   # пересоберёт образ и контейнер
bash tools/sandbox/run.sh pip install -e ".[dev]" -q
```

## Ограничения

- `git` в образ не входит — git-операции выполняются на хосте.
- Путь к внешним данным машино-зависим и хранится только в `sandbox.env` (gitignored).
- При смене пути данных контейнер нужно пересоздать (`docker rm -f`).
