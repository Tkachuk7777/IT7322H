# Мастер-промпт: ITECH Dashboard (NiceGUI + ECharts)

Скопируй этот текст в новый чат с ИИ (или сохрани как `MASTER_GUIDE_v2.md` в проекте). Он содержит всё: архитектуру, нюансы приборов, правила, которые нельзя нарушать, и инструкцию по добавлению новых устройств.

---

## 🤖 Промпт для ИИ (копировать в начало новой задачи)

> Я прикладываю мастер-гайд по проекту **ITECH Dashboard** (NiceGUI + ECharts + SCPI). Изучи разделы 1–4 полностью, прежде чем предлагать код. Особенно жёстко соблюдай:
> - **Раздел 2 (SCPI-нюансы)** — приборы односокетные, нельзя торопиться.
> - **Раздел 3 (Асинхронность)** — любой блокирующий вызов только через `asyncio.to_thread`.
> - **Раздел 4 (Архитектура)** — файлы уже разбиты, не предлагай «всё в одном main.py».
> - **Раздел 5 (Добавление прибора)** — строго по шагам, без перелопачивания существующих файлов.
>
> Не предлагай постоянных TCP-сокетов для IT7322H, не убирай `time.sleep` между SCPI-командами, не используй глобальный `SCPI_LOCK` (он уже per-device). Если просят новый график — ECharts с `scale: True` и Rich Text (`{{red|▲}}`, `{{blue|▼}}`). Если просят новую кнопку — `async def` + `asyncio.to_thread` + `disable()/enable()` + `try/finally`.
>
> Контекст: Debian 12, Python 3.11, venv в `/home/tkachuk_i/venv`, служба `itech-web.service`, порт 8000, `reconnect_timeout=60`.
>
> **Задача:** [текст задачи]

---

## 📚 MASTER GUIDE: ITECH Dashboard

### 1. Общая информация о проекте

- **Назначение:** веб-дашборд для мониторинга и управления лабораторными приборами ITECH.
- **Стек:** Python 3.11, NiceGUI (Vue/Quasar + FastAPI/Uvicorn), ECharts (графики), SCPI over TCP.
- **ОС:** Debian 12.
- **Путь:** `/home/tkachuk_i/scripts/dashboard_all/`
- **Venv:** `/home/tkachuk_i/venv/bin/python`
- **Служба:** `/etc/systemd/system/itech-web.service`
- **Порт:** 8000, host `0.0.0.0`, `reload=False`, `reconnect_timeout=60`.

### 2. Аппаратные и SCPI-нюансы (ЗОЛОТЫЕ ПРАВИЛА)

#### 2.1 ITECH IT7322H (источник питания, `172.16.8.204:30000`)
- **Односокетный.** Держит **одно** TCP-соединение. Между командами нужны паузы.
- **Правило №1:** 1 команда = 1 новый сокет. Никаких keep-alive.
- **Правило №2:** `time.sleep(0.15)` после `connect`, `0.15` после `send` перед `recv`, `0.15` между командами.
- **Правило №3:** ритуал изменения уставок: `*CLS` → пауза 0.15 → `SYST:REM` → пауза 0.2 → `VOLT` → `FREQ` → `CONF:PROT:CURR:RMS` → `SYST:ERR?`.
- **Правило №4:** `settimeout(1.5)`, `retries=2` (если первая попытка упала — вторая через `sleep(0.3)`).
- **Правило №5:** после аварии (OVP/OPP) порт 30000 может «залипнуть» — нужен физический сброс или `OUTP:PROT:CLE`.
- **Правило №6:** если на сервере стоит драйвер Moxa NPort — он может «захватить» 30000. Проверять `ss -tnp | grep 30000`.

**Команды:**
- Уставки: `VOLT?`, `FREQ?`, `CONF:PROT:CURR:RMS?`.
- Измерения: `MEAS:VOLT:AC?`, `MEAS:CURR:AC?`, `MEAS:POW?`, `MEAS:POW:PFAC?`, `MEAS:FREQ?`, `MEAS:CURR:PEAK?`, `OUTP?`.
- Управление: `OUTP 1` / `OUTP 0`.
- `FREQ?` и `PEAK?` — раз в 3 цикла (кэш `_last_freq` / `_last_peak`), чтобы не дёргать прибор.

#### 2.2 ITECH IT8513B+ (электронная нагрузка, `172.16.8.82:4001`)
- **Постоянный сокет** (`self.sock`) — это его нормальная работа, не баг.
- **SCPI должен быть включён в меню прибора** (`http://172.16.8.82/` → `System/Communication/LAN` → `Socket`, порт 4001). Пока не включён — порт 4001 закрыт, Web на 80 работает.
- **При `connect()`:** `*CLS` → `SYST:REM` → `VOLT:OFF 0` → `VOLT:ON 0.1` (сброс порогов Von).
- **Режимы:** CC (ток), CV (напряжение), CW (мощность), CR (сопротивление). Переключение — `SOUR:FUNC CURR|VOLT|POW|RES`, затем `SOUR:CURR <val>` и т.д.
- **Выход:** `INP ON` / `INP OFF` (не `OUTP`!).
- **Сброс защит:** `INP OFF` → `*CLS` → `VOLT:OFF 0` → `VOLT:ON 0.1`.
- **Измерения:** `MEAS:VOLT?`, `MEAS:CURR?`, `MEAS:POW?` (только 3, без PF/Freq/Peak).

#### 2.3 Общие правила SCPI
- `settimeout(1.5)` — компромисс между скоростью отвала и запасом на ответ.
- `retries=2` — вторая попытка с паузой `0.3` сек.
- Между разными командами в цикле — `sleep(0.15)`.
- Логирование: `logger.warning` при `Сбой на команде` + дублирование в `itech_diagnostics.log`.

### 3. Архитектура (файлы в корне)

```
/home/tkachuk_i/scripts/dashboard_all/
├── main.py                 # ui.run() + роутинг /device/{id}
├── devices.py              # BaseDevice, ITECH_IT7322H, ITECH_IT8513B, логгер, фабрика
├── config.py               # «сборщик» из configs/*.py → DEVICES
├── configs/
│   ├── __init__.py
│   ├── itech_1.py          # DEVICE = {...}, ENABLED не нужен (всегда True)
│   └── it8513b_1.py        # DEVICE = {...}, ENABLED = True/False
├── pages_home.py           # @ui.page('/') — карточки приборов
├── pages_itech.py          # build_itech_panel(dev) — панель IT7322H
├── pages_it8513b.py        # build_it8513b_panel(dev) — панель IT8513B
└── itech_diagnostics.log   # лог SCPI
```

#### 3.1 `devices.py` — ключевое
- `BaseDevice` — базовый класс: `_check_ping()`, `self.scpi_lock` (**per-device, не глобальный!**), абстрактные `get_settings/get_measurements/apply_settings/toggle_output`.
- `ITECH_IT7322H` — односокетный, `send_scpi()` с паузами и `retries=2`.
- `ITECH_IT8513B` — постоянный `self.sock`, `_send_raw()` внутри `scpi_lock`.
- **Фабрика в конце файла:** `TYPE_MAP = {"itech": ITECH_IT7322H, "it8513b": ITECH_IT8513B}`, `devices = {}` собирается из `config.DEVICES`.
- **Логгер:** `WebLogHandler` (deque maxlen=100) + `FileHandler` (`itech_diagnostics.log`). Логи идут в `ui.log` на странице прибора.

#### 3.2 `config.py` — сборщик
```python
from configs import itech_1, it8513b_1
DEVICES = {}
DEVICES["itech_1"] = itech_1.DEVICE
if getattr(it8513b_1, "ENABLED", False):
    DEVICES["it8513b_1"] = it8513b_1.DEVICE
```
- `itech_1` всегда включён (нет `ENABLED`).
- `it8513b_1` включается флагом `ENABLED = True` в `configs/it8513b_1.py`.

#### 3.3 `main.py` — роутинг
```python
@ui.page('/device/{device_id}')
def device_page(device_id: str):
    dev = devices.get(device_id)
    if dev is None:
        ui.label('Прибор не найден'); return
    cls_name = dev.__class__.__name__
    if cls_name == "ITECH_IT7322H":
        build_itech_panel(dev)
    elif cls_name == "ITECH_IT8513B":
        build_it8513b_panel(dev)
    else:
        ui.label(f'Нет панели для типа {cls_name}')
```
- Добавление нового типа = новый `elif` + импорт `build_<name>_panel`.

#### 3.4 `pages_home.py` — главная
- Карточки из `devices.items()`: иконка, LED, имя, `host:port`.
- Клик → `ui.navigate.to(f'/device/{dev_id}')`.
- LED обновляется через `ui.timer(0.1, check_status, once=True)` → `while True: await asyncio.to_thread(device._check_ping); await asyncio.sleep(3)`.

#### 3.5 `pages_itech.py` / `pages_it8513b.py` — ключевые паттерны
- **`state = {'running': True, ...}`** — флаг для выхода из `poll_device`.
- **`poll_task = asyncio.create_task(poll_device())`** — вместо `ui.timer(0.5, ...)`. Гарантированно убивается `poll_task.cancel()`.
- **`try/except asyncio.CancelledError`** вокруг `while state['running']` — чтобы `cancel()` не вылетал трейсбеком.
- **`_stop()` + `ui.context.client.on_disconnect(_stop)`** — отмена при уходе со страницы (устраняет зомби-циклы).
- **Кнопки — `async def`:** `btn.disable()` → `await asyncio.to_thread(dev.method, ...)` → `try/finally: btn.enable()`.
- **`load_initial_settings`** — асинхронная подгрузка уставок после отрисовки (не блокирует UI).
- **ECharts:** `scale: True`, Rich Text `{{red|▲}}` / `{{blue|▼}}`, `yAxis.splitLine.lineStyle.type = 'dashed'`.
- **CSV:** `\ufeff` (BOM) + `delimiter=';'` для русского Excel.

### 4. Особенности UI и ECharts

- **NiceGUI = SPA на WebSocket.** `ui.navigate.to('/')` не перезагружает страницу, а меняет роут. `ui.context.client.on_disconnect` — единственный надёжный способ убить фоновые задачи.
- **`ui.timer(0.5, fn, once=True)`** — создаёт корутину, привязанную к странице. При перезагрузке страницы **не убивается** → зомби-циклы. **Заменять на `asyncio.create_task` + `cancel()`**.
- **`ui.echart({...})`** — опции ECharts напрямую. `title.textStyle.rich` для цветных стрелок.
- **`ui.notify(...)`** — всплывающие уведомления (positive/negative/warning).
- **`ui.download(bytes, filename)`** — скачивание CSV.
- **`ui.log(max_lines=50)`** — живой лог на странице.

### 5. Как добавить новый прибор (3 шага)

**Пример: добавляем второй IT7322H (стенд 2) на `172.16.8.205:30000`.**

#### Шаг 1: `configs/itech_2.py`
```python
DEVICE = {
    "type": "itech",
    "name": "ITECH IT7322H (стенд 2)",
    "host": "172.16.8.205",
    "port": 30000,
}
ENABLED = True
```

#### Шаг 2: правка `config.py` (2 строки)
```python
from configs import itech_1, it8513b_1, itech_2   # +itech_2

DEVICES = {}
DEVICES["itech_1"] = itech_1.DEVICE
if getattr(it8513b_1, "ENABLED", False):
    DEVICES["it8513b_1"] = it8513b_1.DEVICE
if getattr(itech_2, "ENABLED", False):            # +2 строки
    DEVICES["itech_2"] = itech_2.DEVICE
```

#### Шаг 3: перезапуск
```bash
sudo systemctl restart itech-web
```

**Всё.** Карточка появится на главной, `/device/itech_2` заработает автоматически (тип `itech` уже есть в `TYPE_MAP`).

#### Если новый **тип** прибора (не itech, не it8513b):
1. В `devices.py` — класс-наследник `BaseDevice` с `self.scpi_lock`, `get_settings`, `get_measurements`, `apply_settings`, `toggle_output`.
2. В `TYPE_MAP` — строка `"newtype": NewDeviceClass`.
3. `pages_<newtype>.py` — функция `build_<newtype>_panel(dev)` (по образцу `pages_itech.py`).
4. В `main.py` — `elif cls_name == "NewDeviceClass": build_<newtype>_panel(dev)`.
5. В `configs/<id>.py` — `"type": "newtype"`.

### 6. Диагностика и отказоустойчивость

- **`nc -zv <ip> <port>`** — проверка TCP.
- **`time python -c "import devices; d=devices.devices['itech_1']; print(d.get_measurements())"`** — быстрый SCPI-тест без UI.
- **`sudo journalctl -u itech-web -n 50 --no-pager`** — логи службы.
- **`> itech_diagnostics.log`** — очистка SCPI-лога (он накапливается).
- **`sudo systemctl restart itech-web`** — после правок `.py`.
- **`systemctl show -p NRestarts -p ActiveState -p SubState itech-web`** — проверка, не в краш-лупе ли служба.
- **`curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" http://127.0.0.1:8000/device/itech_1`** — проверка, что страница отдаётся мгновенно (Event Loop свободен).

### 7. Чего НЕ делать

- ❌ Не использовать постоянный сокет для IT7322H (он односокетный).
- ❌ Не убирать `time.sleep` между SCPI-командами (прибор задыхается, `ERR`).
- ❌ Не использовать глобальный `SCPI_LOCK` — только `self.scpi_lock` (per-device).
- ❌ Не вызывать `dev.get_measurements()` синхронно в обработчике кнопки или в `build_*_panel` — только через `asyncio.to_thread`.
- ❌ Не использовать `ui.timer(N, poll_device, once=True)` для фоновых циклов — только `asyncio.create_task` + `cancel()`.
- ❌ Не забывать `try/except asyncio.CancelledError` в `poll_device`.
- ❌ Не трогать IT8513B, если задача про IT7322H (и наоборот).
- ❌ Не переписывать весь `devices.py` ради одной команды — точечные правки через `sed` или `nano`.

### 8. Полезные команды (шпаргалка)

```bash
# проверка синтаксиса всех файлов
cd /home/tkachuk_i/scripts/dashboard_all
/home/tkachuk_i/venv/bin/python -m py_compile *.py configs/*.py && echo "OK"

# перезапуск службы
sudo systemctl restart itech-web
sleep 2
systemctl is-active itech-web

# проверка, что порт слушается
sudo ss -ltnp | grep 8000

# проверка, что страница отдаётся
curl -s -o /dev/null -w "%{http_code} %{time_total}s\n" http://127.0.0.1:8000/device/itech_1

# ручной SCPI-тест IT7322H
time /home/tkachuk_i/venv/bin/python -c "
import sys; sys.path.insert(0, '.')
import devices
d = devices.devices['itech_1']
print('settings:', d.get_settings())
print('meas:', d.get_measurements())
"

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

## Чек-лист перед постановкой задачи ИИ

- [ ] Приложил этот мастер-гайд.
- [ ] Указал, **какой прибор** (itech_1 / it8513b_1 / новый).
- [ ] Указал, **что именно** (график / кнопка / команда / новый прибор).
- [ ] Указал, **какие файлы трогать** (`pages_itech.py` / `devices.py` / оба).
- [ ] Указал, **какие файлы НЕ трогать** (например, `pages_it8513b.py`).
- [ ] Приложил **актуальное состояние**: `journalctl`, `curl`, вывод SCPI-теста.

---

Всё. Этот гайд покрывает: архитектуру, нюансы обоих приборов, правила асинхронности, паттерны UI, порядок добавления новых устройств и типичные грабли. Если ИИ начнёт предлагать «постоянный сокет для IT7322H» или «убрать `sleep` между командами» — отсылай его к разделам 2.1 и 7.
