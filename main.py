# main.py
# =====================================================================
# ТОЧКА ВХОДА: ui.run() + роутинг
# =====================================================================
from nicegui import ui

# Импортируем страницы — регистрируются декоратором @ui.page
import pages_home       # noqa: F401  (главная '/')
import pages_itech      # noqa: F401
import pages_it8513b    # noqa: F401

from devices import devices
from pages_itech import build_itech_panel
from pages_it8513b import build_it8513b_panel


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
    dark=True,
)
