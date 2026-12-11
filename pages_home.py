# pages_home.py
# =====================================================================
# ГЛАВНАЯ СТРАНИЦА (список приборов)
# =====================================================================
from nicegui import ui
import asyncio
from devices import devices


@ui.page('/')
def index():
    ui.label('Система мониторинга приборов') \
        .classes('text-3xl text-blue-8 font-bold q-mb-lg mt-4 ml-4')

    with ui.row().classes('w-full p-4 gap-6'):
        poll_states = []
        for dev_id, dev in devices.items():
            with ui.card().classes('w-80 cursor-pointer hover:shadow-xl') \
                    .on('click', lambda d=dev_id: ui.navigate.to(f'/device/{d}')):
                with ui.row().classes('items-center w-full justify-between'):
                    ui.icon('developer_board', size='3rem').classes('text-blue-5')
                    led = ui.icon('circle', size='1rem').classes('text-gray-400')
                    state = {'running': True}

                    async def check_status(device=dev, indicator=led, st=state):
                        try:
                            while st['running']:
                                await asyncio.to_thread(device._check_ping)
                                if device.is_pingable:
                                    indicator.classes(remove='text-gray-400 text-red-500',
                                                      add='text-green-500')
                                else:
                                    indicator.classes(remove='text-gray-400 text-green-500',
                                                      add='text-red-500')
                                await asyncio.sleep(3)
                        except asyncio.CancelledError:
                            pass

                    state['task'] = asyncio.create_task(check_status())
                    poll_states.append(state)
                ui.label(dev.name).classes('text-xl font-semibold q-mt-sm')
                ui.label(f"IP: {dev.host}:{dev.port}").classes('text-sm text-gray-500')

    def _stop_polling():
        for st in poll_states:
            st['running'] = False
            task = st.get('task')
            if task is not None:
                task.cancel()

    ui.context.client.on_disconnect(_stop_polling)
