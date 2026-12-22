# Мастер-гайд: ITECH Dashboard (NiceGUI + ECharts) — v3

Скопируй этот текст в новый чат с ИИ или сохрани как `MASTER_GUIDE_v3.md`. Здесь всё: архитектура, нюансы приборов, правила, которые нельзя нарушать, что уже сделано и как добавить новое.

---

## 🤖 Промпт для ИИ (копировать в начало новой задачи)

> Я прикладываю мастер-гайд по проекту **ITECH Dashboard** (NiceGUI + ECharts + SCPI), версия 3. Изучи разделы 1–4 полностью, прежде чем предлагать код. Жёстко соблюдай:
> - **Раздел 2 (SCPI-нюансы)** — приборы односокетные, нельзя торопиться. У IT7322H теперь есть RMT-ритуал: каждая операция входит в `SYST:REM`, делает дело и **обязательно выходит** в `SYST:LOC` (см. п. 2.1, Правило №7).
> - **Раздел 3 (Асинхронность)** — любой блокирующий вызов только через `asyncio.to_thread`.
> - **Раздел 4 (Архитектура)** — файлы уже разбиты, не предлагай «всё в одном main.py». Есть `configs/itech_1.py` и `configs/itech_2.py`.
> - **Раздел 5 (Тёмная тема)** — `ui.run(dark=True)` уже включён. Хардкод-цвета в `pages_*.py` уже подогнаны под тёмный фон.
> - **Раздел 6 (Добавление прибора)** — строго по шагам, без перелопачивания существующих файлов.
>
> Не предлагай постоянных TCP-сокетов для IT7322H, не убирай `time.sleep` между SCPI-командами, не используй глобальный `SCPI_LOCK` (он уже per-device). Если просят новый график — ECharts с `scale: True` и Rich Text (`{{red|▲}}`, `{{blue|▼}}`). Если просят новую кнопку — `async def` + `asyncio.to_thread` + `disable()/enable()` + `try/finally`. Если просят новую команду, меняющую состояние прибора — она должна заходить в `SYST:REM` и выходить в `SYST:LOC` (см. `apply_settings` / `toggle_output` как образец).
>
> Контекст: Debian 12, Python 3.11, venv в `/home/tkachuk_i/venv`, служба `itech-web.service`, порт 8000, `reconnect_timeout=60`, NiceGUI 3.18.0.
>
> **Задача:** [текст задачи]

---

## 📚 MASTER GUIDE: ITECH Dashboard (v3)

### 1. Общая информация о проекте

- **Назначение:** веб-дашборд для мониторинга и управления лабораторными приборами ITECH.
- **Стек:** Python 3.11, NiceGUI 3.18.0 (Vue/Quasar + FastAPI/Uvicorn), ECharts (графики), SCPI over TCP.
- **ОС:** Debian 12.
- **Путь:** `/home/tkachuk_i/scripts/dashboard_all/`
- **Venv:** `/home/tkachuk_i/venv/bin/python`
- **Служба:** `/etc/systemd/system/itech-web.service`
- **Порт:** 8000, host `0.0.0.0`, `reload=False`, `reconnect_timeout=60`, **`dark=True`**.

**Что уже есть (актуальный состав):**
- `itech_1` — ITECH IT7322H, `172.16.8.204:30000` (основной стенд).
- `itech_2` — ITECH IT7322H, `172.16.8.217:30000` (стенд 2, добавлен в v3).
- `it8513b_1` — ITECH IT8513B+, `172.16.8.82:4001` (электронная нагрузка, `ENABLED = False` по умолчанию — включается флагом).

---

### 2. Аппаратные и SCPI-нюансы (ЗОЛОТЫЕ ПРАВИЛА)

#### 2.1 ITECH IT7322H (источник питания, `172.16.8.204:30000` и `172.16.8.217:30000`)

- **Односокетный.** Держит **одно** TCP-соединение. Между командами нужны паузы.
- **Правило №1:** 1 команда = 1 новый сокет. Никаких keep-alive.
- **Правило №2:** `time.sleep(0.15)` после `connect`, `0.15` после `send` перед `recv`, `0.15` между командами.
- **Правило №3:** ритуал изменения уставок: `*CLS` → пауза 0.15 → `SYST:REM` → пауза 0.2 → `VOLT` → `FREQ` → `CONF:PROT:CURR:RMS` → `SYST:ERR?`.
- **Правило №4:** `settimeout(1.5)`, `retries=2` (если первая попытка упала — вторая через `sleep(0.3)`).
- **Правило №5:** после аварии (OVP/OPP) порт 30000 может «залипнуть» — нужен физический сброс или `OUTP:PROT:CLE`.
- **Правило №6:** если на сервере стоит драйвер Moxa NPort — он может «захватить» 30000. Проверять `ss -tnp | grep 30000`.
- **Правило №7 (новое, v3): RMT → работа → LOC.** Каждая операция, меняющая состояние прибора (`apply_settings`, `toggle_output`), должна **сама** заходить в `SYST:REM`, делать дело, проверять `SYST:ERR?` и **обязательно выходить** в `SYST:LOC`. Прибор не должен оставаться в удалённом режиме после клика кнопки — иначе физические кнопки на передней панели перестают работать.

**Образец ритуала RMT→LOC (как в `apply_settings`):**

```python
self.send_scpi("*CLS", expect_response=False)
time.sleep(0.15)
self.send_scpi("SYST:REM", expect_response=False)   # вошли в RMT
time.sleep(0.2)
# ... здесь полезные команды: VOLT / FREQ / CONF:PROT:CURR:RMS / OUTP 0|1 ...
err = self.send_scpi("SYST:ERR?")                   # проверили, что применилось
time.sleep(0.15)
self.send_scpi("SYST:LOC", expect_response=False)   # обязательно вышли в LOC
return err
```

**Метод `set_local()` — страховка при уходе со страницы.** Вызывается из `_stop()` в `pages_itech.py` при `on_disconnect`. Идемпотентен — лишний `SYST:LOC` прибору не вредит. Оставлен на случай, если страницу закрыли в момент, когда операция не отработала до конца.

**Команды:**
- Уставки: `VOLT?`, `FREQ?`, `CONF:PROT:CURR:RMS?`.
- Измерения: `MEAS:VOLT:AC?`, `MEAS:CURR:AC?`, `MEAS:POW?`, `MEAS:POW:PFAC?`, `MEAS:FREQ?`, `MEAS:CURR:PEAK?`, `OUTP?`.
- Управление: `OUTP 1` / `OUTP 0`, `SYST:REM`, `SYST:LOC`.
- `FREQ?` и `PEAK?` — раз в 3 цикла (кэш `_last_freq` / `_last_peak`), чтобы не дёргать прибор.

#### 2.2 ITECH IT8513B+ (электронная нагрузка, `172.16.8.82:4001`)

- **Постоянный сокет** (`self.sock`) — это его нормальная работа, не баг.
- **SCPI должен быть включён в меню прибора** (`http://172.16.8.82/` → `System/Communication/LAN` → `Socket`, порт 4001). Пока не включён — порт 4001 закрыт, Web на 80 работает.
- **При `connect()`:** `*CLS` → `SYST:REM` → `VOLT:OFF 0` → `VOLT:ON 0.1` (сброс порогов Von).
- **Режимы:** CC (ток), CV (напряжение), CW (мощность), CR (сопротивление). Переключение — `SOUR:FUNC CURR|VOLT|POW|RES`, затем `SOUR:CURR <val>` и т.д.
- **Выход:** `INP ON` / `INP OFF` (не `OUTP`!).
- **Сброс защит:** `INP OFF` → `*CLS` → `VOLT:OFF 0` → `VOLT:ON 0.1`.
- **Измерения:** `MEAS:VOLT?`, `MEAS:CURR?`, `MEAS:POW?` (только 3, без PF/Freq/Peak).
- **При `disconnect()`:** `INP OFF` → `SYST:LOC` → закрыть сокет.

#### 2.3 Общие правила SCPI

- `settimeout(1.5)` — компромисс между скоростью отвала и запасом на ответ.
- `retries=2` — вторая попытка с паузой `0.3` сек.
- Между разными командами в цикле — `sleep(0.15)`.
- Логирование: `logger.warning` при `Сбой на команде` + дублирование в `itech_diagnostics.log`.
- **Ping ≠ RMT.** Зелёная точка на главной — это ICMP (`ping -c 1 -W 1 <host>`). Она **не зависит** от того, в каком SCPI-режиме прибор (RMT/LOC). Прибор в сети → точка зелёная. Это специально не трогали.

---

### 3. Архитектура (файлы в корне)

```
/home/tkachuk_i/scripts/dashboard_all/
├── main.py                 # ui.run(dark=True) + роутинг /device/{id}
├── devices.py              # BaseDevice, ITECH_IT7322H (+set_local), ITECH_IT8513B, логгер, фабрика
├── config.py               # «сборщик» из configs/*.py → DEVICES (itech_1, itech_2, [it8513b_1])
├── configs/
│   ├── __init__.py
│   ├── itech_1.py          # DEVICE = {...}, ENABLED не нужен (всегда True)
│   ├── itech_2.py          # DEVICE = {...}, ENABLED = True/False
│   └── it8513b_1.py        # DEVICE = {...}, ENABLED = True/False
├── pages_home.py           # @ui.page('/') — карточки приборов + шапка с иконкой
├── pages_itech.py          # build_itech_panel(dev) — панель IT7322H
├── pages_it8513b.py        # build_it8513b_panel(dev) — панель IT8513B
└── itech_diagnostics.log   # лог SCPI
```

#### 3.1 `devices.py` — ключевое

- `BaseDevice` — базовый класс: `_check_ping()`, `self.scpi_lock` (**per-device, не глобальный!**), абстрактные `get_settings/get_measurements/apply_settings/toggle_output`.
- `ITECH_IT7322H` — односокетный, `send_scpi()` с паузами и `retries=2`. **Методы:**
  - `send_scpi(cmd, expect_response=True, retries=2)` — 1 команда = 1 сокет.
  - `get_settings()`, `get_measurements()` — чтение.
  - `apply_settings(v, f, c)` — RMT → уставки → ERR? → **LOC** → return err.
  - `toggle_output(current_state)` — RMT → `OUTP 0|1` → ERR? → **LOC** → return err.
  - `set_local()` — страховочный `SYST:LOC`, вызывается из `_stop()` при уходе со страницы.
- `ITECH_IT8513B` — постоянный `self.sock`, `_send_raw()` внутри `scpi_lock`. Без изменений с v2.
- **Фабрика в конце файла:** `TYPE_MAP = {"itech": ITECH_IT7322H, "it8513b": ITECH_IT8513B}`, `devices = {}` собирается из `config.DEVICES`.
- **Логгер:** `WebLogHandler` (deque maxlen=100) + `FileHandler` (`itech_diagnostics.log`). Логи идут в `ui.log` на странице прибора.

#### 3.2 `config.py` — сборщик (актуальное состояние)

```python
from configs import itech_1, it8513b_1, itech_2

DEVICES = {}
DEVICES["itech_1"] = itech_1.DEVICE

if getattr(it8513b_1, "ENABLED", False):
    DEVICES["it8513b_1"] = it8513b_1.DEVICE

# ── ITECH IT7322H (стенд 2, 172.16.8.217) ──
if getattr(itech_2, "ENABLED", False):
    DEVICES["itech_2"] = itech_2.DEVICE
```

- `itech_1` всегда включён (нет `ENABLED`).
- `itech_2` и `it8513b_1` — по флагу `ENABLED` в соответствующем `configs/*.py`.

#### 3.3 `main.py` — роутинг + тёмная тема

```python
@ui.page('/device/{device_id}')
def device_page(device_id: str):
    if device_id not in devices:
        ui.label('Прибор не найден').classes('text-red-500 text-2xl p-4')
        return
    dev = devices[device_id]
    cls_name = dev.__class__.__name__
    if cls_name == "ITECH_IT7322H":
        build_itech_panel(dev)
    elif cls_name == "ITECH_IT8513B":
        build_it8513b_panel(dev)
    else:
        ui.label(f'Нет панели для типа {cls_name}').classes('text-red-500')

ui.run(
    title="ITECH Dashboard",
    port=8000,
    host='0.0.0.0',
    reload=False,
    reconnect_timeout=60,
    dark=True,                    # ← глобальная тёмная тема Quasar
)
```

- Роутинг по классу прибора, не по `dev_id` — новый `itech_2` подхватывается автоматически, править `main.py` под каждый новый прибор не нужно.
- `dark=True` перекрашивает все Quasar-компоненты на всех страницах сразу.

#### 3.4 `pages_home.py` — главная (актуальное состояние)

Шапка (v3):

```python
with ui.row().classes('w-full items-center justify-center gap-3 q-mb-lg mt-4'):
    ui.icon('memory', size='2.5rem').classes('text-cyan-4')
    ui.label('Система мониторинга приборов') \
        .classes('text-4xl text-cyan-3 font-bold font-mono tracking-wider')
```

- Иконка `memory` (микрочип), `cyan-4`.
- Текст `cyan-3`, `text-4xl`, `font-mono`, `tracking-wider`, по центру.
- Карточки из `devices.items()`: иконка `developer_board`, LED, имя, `host:port`.
- Клик → `ui.navigate.to(f'/device/{dev_id}')`.
- LED-статус: `while True: await asyncio.to_thread(device._check_ping); await asyncio.sleep(3)` через `asyncio.create_task` + `cancel()` в `on_disconnect`. ICMP, от RMT не зависит.

#### 3.5 `pages_itech.py` — ключевые паттерны (актуальное состояние)

- **`state = {'running': True, 'settings_loaded': False, ...}`** — флаги для выхода из `poll_device` и защиты полей от перетирания.
- **`poll_task = asyncio.create_task(poll_device())`** — вместо `ui.timer(0.5, ...)`. Гарантированно убивается `poll_task.cancel()`.
- **`try/except asyncio.CancelledError`** вокруг `while state['running']` — чтобы `cancel()` не вылетал трейсбеком.
- **`_stop()` + `ui.context.client.on_disconnect(_stop)`** — отмена при уходе со страницы + **вызов `dev.set_local()` в потоке** (страховка от залипания в RMT).
- **Кнопки — `async def`:** `btn.disable()` → `await asyncio.to_thread(dev.method, ...)` → `try/finally: btn.enable()`.
- **`apply_settings` (обработчик)** — первым делом ставит `state['settings_loaded'] = True`, чтобы `load_initial_settings` не перетёр поля.
- **`load_initial_settings`** — асинхронная подгрузка уставок после отрисовки. Проверяет `state.get('settings_loaded')` **до** и **после** `get_settings` — если юзер успел кликнуть «Применить», поле не перетирается старым значением.
- **ECharts:** `scale: True`, Rich Text `{{red|▲}}` / `{{blue|▼}}`, `yAxis.splitLine.lineStyle.type = 'dashed'`.
- **CSV:** `\ufeff` (BOM) + `delimiter=';'` для русского Excel.

**Фрагмент `_stop()` (актуально):**

```python
def _stop():
    state['running'] = False
    try:
        poll_task.cancel()
    except Exception:
        pass
    # Страховка: вернуть прибор в LOC при уходе со страницы
    try:
        asyncio.create_task(asyncio.to_thread(dev.set_local))
    except Exception:
        pass

ui.context.client.on_disconnect(_stop)
```

---

### 4. Тёмная тема (v3)

**Включена глобально:** `ui.run(..., dark=True)` в `main.py`. Перекрашивает всё: карточки, инпуты, кнопки, диалоги, notify, `ui.log`.

**Хардкод-цвета, подогнанные под тёмный фон (уже сделано):**

| Файл | Было | Стало |
|---|---|---|
| `pages_itech.py` | `bg-gray-100 p-2 rounded mb-4` | `bg-gray-800 p-2 rounded mb-4` |
| `pages_itech.py` | `bg-gray-50 p-3 rounded shadow-sm` | `bg-gray-800 p-3 rounded shadow-sm` |
| `pages_home.py` | `text-blue-8 font-bold q-mb-lg` | `text-blue-3 font-bold q-mb-lg` (в шапке с иконкой — `text-cyan-3`) |

**Что уже тёмное по умолчанию и не трогалось:**
- `bg-gray-900 text-white` (карточка статуса на странице прибора) — ок.
- `bg-black text-gray-300` / `bg-black text-yellow-400` (`ui.log`, таймер) — ок.
- `ui.log` (Quasar log) — ок.

**Если при добавлении нового UI-элемента появляется светлое пятно** — ищи `bg-gray-100/50/white` и меняй на `bg-gray-800`. Или на `ui.run`-уровне уже тёмно, значит проблема в конкретном хардкоде класса.

---

### 5. Особенности UI и ECharts

- **NiceGUI = SPA на WebSocket.** `ui.navigate.to('/')` не перезагружает страницу, а меняет роут. `ui.context.client.on_disconnect` — единственный надёжный способ убить фоновые задачи + страховочно вызвать `set_local`.
- **`ui.timer(0.5, fn, once=True)`** — создаёт корутину, привязанную к странице. При перезагрузке страницы **не убивается** → зомби-циклы. **Заменять на `asyncio.create_task` + `cancel()`**.
- **`ui.echart({...})`** — опции ECharts напрямую. `title.textStyle.rich` для цветных стрелок `{{red|▲}}` / `{{blue|▼}}`.
- **`ui.notify(...)`** — всплывающие уведомления (positive/negative/warning).
- **`ui.download(bytes, filename)`** — скачивание CSV.
- **`ui.log(max_lines=50)`** — живой лог на странице.
- **Тёмная тема:** `ui.run(dark=True)` уже включён. Новые UI-элементы — без хардкода светлых фонов.

---

### 6. Как добавить новый прибор (3 шага)

#### Случай А: новый IT7322H (аналогичный itech_1 / itech_2)

**Шаг 1: `configs/itech_3.py`**
```python
DEVICE = {
    "type": "itech",
    "name": "ITECH IT7322H №3",
    "host": "172.16.8.XXX",
    "port": 30000,
}
ENABLED = True
```

**Шаг 2: правка `config.py` (2 строки)**
```python
from configs import itech_1, it8513b_1, itech_2, itech_3   # +itech_3

# ...
if getattr(itech_3, "ENABLED", False):                     # +2 строки
    DEVICES["itech_3"] = itech_3.DEVICE
```

**Шаг 3: перезапуск**
```bash
cd /home/tkachuk_i/scripts/dashboard_all
/home/tkachuk_i/venv/bin/python -m py_compile *.py configs/*.py && echo "SYNTAX OK"
sudo systemctl restart itech-web
```

**Всё.** Карточка появится на главной, `/device/itech_3` заработает автоматически — тип `itech` уже есть в `TYPE_MAP`, роутинг идёт по классу `ITECH_IT7322H`.

#### Случай Б: новый **тип** прибора (не itech, не it8513b)

1. В `devices.py` — класс-наследник `BaseDevice` с `self.scpi_lock`, `get_settings`, `get_measurements`, `apply_settings`, `toggle_output`. Если прибор меняет состояние — внутри этих методов RMT→работа→LOC (по образцу IT7322H) или своя логика.
2. В `TYPE_MAP` — строка `"newtype": NewDeviceClass`.
3. `pages_<newtype>.py` — функция `build_<newtype>_panel(dev)` (по образцу `pages_itech.py`).
4. В `main.py` — `elif cls_name == "NewDeviceClass": build_<newtype>_panel(dev)`.
5. В `configs/<id>.py` — `"type": "newtype"`.

---

### 7. Диагностика и отказоустойчивость

- **`nc -zv <ip> <port>`** — проверка TCP.
- **`time python -c "import devices; d=devices.devices['itech_2']; print(d.get_measurements())"`** — быстрый SCPI-тест без UI.
- **`sudo journalctl -u itech-web -n 50 --no-pager`** — логи службы.
- **`> itech_diagnostics.log`** — очистка SCPI-лога (накапливается).
- **`sudo systemctl restart itech-web`** — после правок `.py`.
- **`systemctl show -p NRestarts -p ActiveState -p SubState itech-web`** — проверка, не в краш-лупе ли служба.
- **`curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" http://127.0.0.1:8000/device/itech_2`** — проверка, что страница отдаётся мгновенно (Event Loop свободен).

**Проверка RMT→LOC-логики вручную (без UI):**

```bash
cd /home/tkachuk_i/scripts/dashboard_all
> itech_diagnostics.log
/home/tkachuk_i/venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import devices
d = devices.devices['itech_2']
print('apply :', d.apply_settings('220.0', '50.0', '3.0'))
print('toggle:', d.toggle_output('0'))
print('toggle:', d.toggle_output('1'))
"
tail -60 itech_diagnostics.log
```

В логе после каждой операции должна быть цепочка: `SYST:REM` → команды → `SYST:ERR?` → **`SYST:LOC`**. Никаких `Сбой на команде` / `ERR`.

**Проверка `settings_loaded` (фикс race-condition):**

```bash
grep -n "settings_loaded" pages_itech.py
```

Должно быть ровно **5 строк**:
1. `'settings_loaded': False,` — в `state`.
2. `state['settings_loaded'] = True` — первая строка `apply_settings`.
3. `if not state['running'] or state.get('settings_loaded'):` — в `load_initial_settings`.
4. `if state.get('settings_loaded'):` — там же, после `get_settings`.
5. `state['settings_loaded'] = True` — там же, после проверки.

**Проверка тёмной темы:**

```bash
grep -n "dark=True" main.py                       # должно быть 1 вхождение
grep -rn "bg-gray-100\|bg-gray-50\|text-blue-8" pages_*.py   # должно быть пусто
```

---

### 8. Чего НЕ делать

- ❌ Не использовать постоянный сокет для IT7322H (он односокетный).
- ❌ Не убирать `time.sleep` между SCPI-командами (прибор задыхается, `ERR`).
- ❌ Не использовать глобальный `SCPI_LOCK` — только `self.scpi_lock` (per-device).
- ❌ Не вызывать `dev.get_measurements()` синхронно в обработчике кнопки или в `build_*_panel` — только через `asyncio.to_thread`.
- ❌ Не использовать `ui.timer(N, poll_device, once=True)` для фоновых циклов — только `asyncio.create_task` + `cancel()`.
- ❌ Не забывать `try/except asyncio.CancelledError` в `poll_device`.
- ❌ Не трогать IT8513B, если задача про IT7322H (и наоборот).
- ❌ Не переписывать весь `devices.py` ради одной команды — точечные правки через `sed` или `nano`.
- ❌ **Не оставлять прибор в RMT после операции.** Если добавляешь новую команду, меняющую состояние прибора, — она обязана выйти в `SYST:LOC` перед `return`. Иначе физические кнопки на панели перестанут работать.
- ❌ **Не убирать `set_local()` из `_stop()`.** Это страховка при уходе со страницы; `SYST:LOC` идемпотентен, лишним не бывает.
- ❌ **Не убирать `settings_loaded`.** Без него `load_initial_settings` перетирает поля после быстрого клика «Применить» (баг воспроизводился: вводишь 220.0 — в поле возвращается 221.0).
- ❌ **Не менять `dark=True` на `ui.dark_mode(True)`.** Глобальный `ui.run(dark=True)` уже стоит; `ui.dark_mode` — fallback для старых версий NiceGUI (< 3.x), здесь не нужен.
- ❌ **Не добавлять светлые хардкод-фоны** (`bg-gray-100`, `bg-gray-50`, `bg-white`) в новые элементы — они вылезут светлыми пятнами на тёмной теме.

---

### 9. Полезные команды (шпаргалка)

```bash
# проверка синтаксиса всех файлов
cd /home/tkachuk_i/scripts/dashboard_all
/home/tkachuk_i/venv/bin/python -m py_compile *.py configs/*.py && echo "SYNTAX OK"

# перезапуск службы
sudo systemctl restart itech-web
sleep 2
systemctl is-active itech-web

# проверка, что порт слушается
sudo ss -ltnp | grep 8000

# проверка, что страницы отдаются
curl -s -o /dev/null -w "home:    %{http_code} %{time_total}s\n" http://127.0.0.1:8000/
curl -s -o /dev/null -w "itech_1: %{http_code} %{time_total}s\n" http://127.0.0.1:8000/device/itech_1
curl -s -o /dev/null -w "itech_2: %{http_code} %{time_total}s\n" http://127.0.0.1:8000/device/itech_2

# ручной SCPI-тест IT7322H (itech_1)
time /home/tkachuk_i/venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import devices
d = devices.devices['itech_1']
print('settings:', d.get_settings())
print('meas:', d.get_measurements())
"

# ручной SCPI-тест IT7322H (itech_2)
time /home/tkachuk_i/venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import devices
d = devices.devices['itech_2']
print('settings:', d.get_settings())
print('meas:', d.get_measurements())
"

# проверка RMT→LOC (должен быть SYST:LOC после каждого блока)
> /home/tkachuk_i/scripts/dashboard_all/itech_diagnostics.log
/home/tkachuk_i/venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import devices
d = devices.devices['itech_2']
print(d.apply_settings('220.0', '50.0', '3.0'))
"
tail -40 /home/tkachuk_i/scripts/dashboard_all/itech_diagnostics.log

# ручной SCPI-тест IT8513B
time /home/tkachuk_i/venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import devices
d = devices.devices['it8513b_1']
print('settings:', d.get_settings())
print('meas:', d.get_measurements())
"

# очистка лога SCPI
> /home/tkachuk_i/scripts/dashboard_all/itech_diagnostics.log

# сброс счётчика перезапусков службы
sudo systemctl reset-failed itech-web
```

---

### 10. История изменений

**v3 (текущая) — 2026-12-22:**
- ➕ `configs/itech_2.py` — второй IT7322H (`172.16.8.217:30000`), `name = "ITECH IT7322H №2"`.
- ➕ `config.py`: импорт `itech_2` + регистрация в `DEVICES` по флагу `ENABLED`.
- ➕ `main.py`: `ui.run(..., dark=True)` — глобальная тёмная тема.
- ➕ `pages_itech.py`: `bg-gray-100/50` → `bg-gray-800`.
- ➕ `pages_home.py`: `text-blue-8` → `text-blue-3`; шапка переделана — иконка `memory`, моноширинный шрифт, по центру (`ui.row` с `justify-center` + `ui.icon` + `ui.label`).
- ➕ `devices.py`: метод `set_local()` у `ITECH_IT7322H`; `apply_settings` и `toggle_output` теперь заканчиваются `SYST:LOC` (RMT→работа→LOC).
- ➕ `pages_itech.py`: `_stop()` вызывает `dev.set_local()` в потоке при уходе со страницы (страховка).
- ➕ `pages_itech.py`: флаг `settings_loaded` — фикс race condition между `load_initial_settings` и быстрым `apply_settings` (поле больше не перетирается старым значением после клика «Применить»).
- ✅ Бэкапы `*.bak-*` удалены после проверки.

**v2 (предыдущая):**
- Первый IT7322H + IT8513B, базовые панели, ECharts, CSV-экспорт, `poll_device` через `asyncio.create_task` + `cancel()`.

---

## Чек-лист перед постановкой задачи ИИ

- [ ] Приложил этот мастер-гайд (v3).
- [ ] Указал, **какой прибор** (`itech_1` / `itech_2` / `it8513b_1` / новый).
- [ ] Указал, **что именно** (график / кнопка / команда / новый прибор).
- [ ] Указал, **какие файлы трогать** (`pages_itech.py` / `devices.py` / оба).
- [ ] Указал, **какие файлы НЕ трогать** (например, `pages_it8513b.py`, `pages_home.py`).
- [ ] Приложил **актуальное состояние**: `journalctl`, `curl`, вывод SCPI-теста, `tail itech_diagnostics.log`.
- [ ] Если задача меняет состояние прибора — явно напомнил про RMT→LOC (п. 2.1, Правило №7).

---

Всё. Этот гайд покрывает: актуальную архитектуру (с `itech_2`), RMT→LOC-логику, фикс race condition, тёмную тему, нюансы обоих приборов, правила асинхронности, паттерны UI, порядок добавления новых устройств и типичные грабли. Если ИИ начнёт предлагать «постоянный сокет для IT7322H», «убрать `sleep` между командами» или «оставить прибор в RMT» — отсылай его к разделам 2.1, 7 и 8.
