# pages_itech.py
# =====================================================================
# СТРАНИЦА ПРИБОРА ITECH IT7322H
# =====================================================================
from nicegui import ui
import asyncio
import time
import csv
import io
from devices import web_handler


def build_itech_panel(dev):
    MAX_LOG_ROWS = 100_000
    state = {
        'running': True, 'polling': False,
        'timer_running': False, 'timer_start': 0, 'elapsed': 0.0,
        'log_data': [], 'out_state': '0', 'settings_loaded': False,
        'times': [], 'volts': [], 'currs': [], 'powers': [], 'pfs': [], 'peaks': [],
    }
    v_val, f_val, c_val = "220.0", "50.0", "3.0"

    with ui.row().classes('w-full items-center bg-gray-800 p-2 rounded mb-4'):
        ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat round')
        ui.label(dev.name).classes('text-2xl font-bold ml-2')
        status_led = ui.icon('circle', size='1.2rem').classes('ml-auto text-gray-400')
        status_txt = ui.label('Ожидание...').classes('ml-2 text-sm text-gray-500')
        ui.button('Перезагрузить', icon='refresh',
                  on_click=lambda: ui.navigate.reload()).props('flat color=orange ml-4')

    with ui.row().classes('w-full no-wrap gap-4'):
        with ui.column().classes('w-2/3 gap-4'):
            with ui.card().classes('w-full'):
                ui.label('⚙ Управление').classes('text-md font-bold text-blue-7 mb-2')
                with ui.row().classes('items-end gap-4'):
                    in_v = ui.input('Напряжение (V)', value=v_val).classes('w-24')
                    in_f = ui.input('Частота (Hz)', value=f_val).classes('w-24')
                    in_c = ui.input('Предел тока (A)', value=c_val).classes('w-24')
                    btn_apply = ui.button('ПРИМЕНИТЬ', color='blue')
                    btn_out = ui.button('Включить выход', color='green').classes('ml-auto')

            with ui.row().classes('w-full justify-around items-center bg-gray-800 p-3 rounded shadow-sm'):
                lbl_v = ui.label('0.000 V').classes('text-3xl text-blue-6 font-mono font-bold')
                lbl_i = ui.label('0.000 A').classes('text-3xl text-red-6 font-mono font-bold')
                lbl_p = ui.label('0.000 W').classes('text-3xl text-green-6 font-mono font-bold')
                with ui.column().classes('items-center gap-0'):
                    lbl_pf = ui.label('0.000').classes('text-xl text-purple-6 font-mono font-bold')
                    ui.label('PF').classes('text-xs text-gray-500 font-bold')
                with ui.column().classes('items-center gap-0'):
                    lbl_f = ui.label('0.000 Hz').classes('text-xl text-gray-6 font-mono')
                    lbl_peak = ui.label('0.000 A').classes('text-sm text-orange-6 font-mono')

            def create_chart(title, color):
                return ui.echart({
                    'title': {'text': title, 'left': 'left',
                              'textStyle': {'fontSize': 12, 'color': color, 'fontWeight': 'bold'},
                              'rich': {'red': {'color': '#f44336'}, 'blue': {'color': '#2196f3'}}},
                    'tooltip': {'trigger': 'axis'},
                    'xAxis': {'type': 'category', 'data': [], 'axisLabel': {'show': False}},
                    'yAxis': {'type': 'value', 'scale': True,
                              'splitLine': {'lineStyle': {'type': 'dashed'}}},
                    'series': [{'type': 'line', 'data': [], 'smooth': True,
                                'itemStyle': {'color': color}}],
                    'grid': {'left': '10%', 'right': '5%', 'top': '25%', 'bottom': '10%'},
                }).classes('w-full h-40')

            chart_v = create_chart("Напряжение (V)", "#2196f3")
            chart_i = ui.echart({
                'title': {'text': "Ток (A)", 'left': 'left',
                          'textStyle': {'fontSize': 12, 'color': '#f44336', 'fontWeight': 'bold'},
                          'rich': {'red': {'color': '#f44336'}, 'blue': {'color': '#2196f3'}}},
                'tooltip': {'trigger': 'axis'},
                'legend': {'data': ['RMS', 'Пиковый'], 'right': '5%', 'top': '0%'},
                'xAxis': {'type': 'category', 'data': [], 'axisLabel': {'show': False}},
                'yAxis': {'type': 'value', 'scale': True,
                          'splitLine': {'lineStyle': {'type': 'dashed'}}},
                'series': [
                    {'name': 'RMS', 'type': 'line', 'data': [], 'smooth': True,
                     'itemStyle': {'color': '#f44336'}},
                    {'name': 'Пиковый', 'type': 'line', 'data': [], 'smooth': True,
                     'itemStyle': {'color': '#ff9800'}},
                ],
                'grid': {'left': '10%', 'right': '5%', 'top': '25%', 'bottom': '10%'},
            }).classes('w-full h-40')
            chart_p = create_chart("Мощность (W)", "#4caf50")
            chart_pf = create_chart("Коэффициент мощности (PF)", "#9c27b0")

        with ui.column().classes('w-1/3 gap-4'):
            with ui.card().classes('w-full'):
                ui.label('⏱ Запись данных').classes('text-md font-bold text-green-7 mb-2')
                with ui.row().classes('items-center w-full justify-between mb-2'):
                    lbl_timer = ui.label('0.0').classes(
                        'text-3xl font-mono bg-black text-yellow-400 p-2 rounded w-24 text-center')
                    btn_timer = ui.button(icon='play_arrow', color='green').props('round')
                    btn_reset_timer = ui.button('Сброс', icon='refresh', color='red').props('flat')
                btn_export = ui.button('💾 ЭКСПОРТ В EXCEL', color='teal').classes('w-full')

            with ui.card().classes('w-full flex-grow bg-gray-900 text-white'):
                ui.label('🩺 Статус прибора').classes('text-md font-bold text-yellow-400')
                lbl_sys_err = ui.label('Ожидание...').classes('text-sm text-green-400 font-mono')
                ui.separator().classes('bg-gray-700 my-2')
                ui.label('Живой лог:').classes('text-xs text-gray-400')
                log_view = ui.log(max_lines=50).classes('w-full h-64 text-xs font-mono bg-black text-gray-300')

    async def apply_settings():
        state['settings_loaded'] = True
        btn_apply.disable()
        try:
            res = await asyncio.to_thread(
                dev.apply_settings, in_v.value, in_f.value, in_c.value)
            if "0,No error" in (res or ""):
                ui.notify('Уставки применены', type='positive')
            else:
                ui.notify(f'Ошибка: {res}', type='negative')
        except Exception as e:
            ui.notify(f'Ошибка: {e}', type='negative')
        finally:
            btn_apply.enable()

    async def toggle_out():
        btn_out.disable()
        try:
            res = await asyncio.to_thread(dev.toggle_output, state['out_state'])
            if "0,No error" in (res or ""):
                state['out_state'] = '0' if state['out_state'] == '1' else '1'
                if state['out_state'] == '1':
                    btn_out.set_text('Выключить выход'); btn_out.props('color=red')
                else:
                    btn_out.set_text('Включить выход'); btn_out.props('color=green')
            else:
                ui.notify(f'Ошибка: {res}', type='negative')
        except Exception as e:
            ui.notify(f'Ошибка: {e}', type='negative')
        finally:
            btn_out.enable()

    def toggle_timer():
        if state['timer_running']:
            state['timer_running'] = False
            btn_timer.props('icon=play_arrow color=green')
        else:
            if state['elapsed'] == 0.0:
                state['log_data'] = []
                state['times'], state['volts'], state['currs'], state['powers'], \
                    state['pfs'], state['peaks'] = [], [], [], [], [], []
            state['timer_running'] = True
            state['timer_start'] = time.time() - state['elapsed']
            btn_timer.props('icon=pause color=orange')

    def reset_timer():
        state['timer_running'] = False
        state['elapsed'] = 0.0
        lbl_timer.set_text('0.0')
        btn_timer.props('icon=play_arrow color=green')
        state['log_data'] = []
        state['times'], state['volts'], state['currs'], state['powers'], \
            state['pfs'], state['peaks'] = [], [], [], [], [], []
        for c in [chart_v, chart_i, chart_p, chart_pf]:
            c.options['xAxis']['data'] = []
            if c == chart_i:
                c.options['series'][0]['data'] = []
                c.options['series'][1]['data'] = []
            else:
                c.options['series'][0]['data'] = []
            c.update()

    def export_csv():
        if not state['log_data']:
            ui.notify('Нет данных для экспорта', type='warning')
            return
        output = io.StringIO()
        output.write('\ufeff')
        writer = csv.writer(output, delimiter=';')
        writer.writerow(["Время (сек)", "Напряжение (В)", "Ток (А)",
                         "Мощность (Вт)", "PF", "Пиковый ток (А)"])
        for row in state['log_data']:
            writer.writerow(row)
        ui.download(output.getvalue().encode('utf-8'), 'itech_data.csv')

    def _on_poll_done(fut):
        # поток to_thread завершился — снимаем защиту и забираем исключение
        state['polling'] = False
        try:
            fut.exception()
        except Exception:
            pass

    async def poll_device():
        try:
            while state['running']:
                # защита: to_thread не отменяется, поэтому при зависании прибора
                # не плодим новые потоки в очередь на scpi_lock
                if state['polling']:
                    await asyncio.sleep(1.0)
                    continue

                state['polling'] = True
                poll_fut = asyncio.create_task(asyncio.to_thread(dev.get_measurements))
                try:
                    data, err = await asyncio.wait_for(
                        asyncio.shield(poll_fut), timeout=15.0)
                except asyncio.TimeoutError:
                    data, err = None, "Timeout"
                except Exception as e:
                    data, err = None, str(e)
                finally:
                    if poll_fut.done():
                        _on_poll_done(poll_fut)
                    else:
                        # поток продолжает висеть — флаг снимется по завершении
                        poll_fut.add_done_callback(_on_poll_done)

                if not state['running']:
                    break

                while web_handler.log_buffer:
                    msg, level = web_handler.log_buffer.popleft()
                    log_view.push(msg)

                if err and err != "0,No error":
                    lbl_sys_err.set_text(err)
                    lbl_sys_err.classes(remove='text-green-400', add='text-red-500')
                else:
                    lbl_sys_err.set_text("0, No error")
                    lbl_sys_err.classes(remove='text-red-500', add='text-green-400')

                if data:
                    status_led.classes(remove='text-gray-400 text-red-500', add='text-green-500')
                    status_txt.set_text(f"Онлайн | {time.strftime('%H:%M:%S')}")
                    v, i, p, pf, f, peak, out_st = data
                    lbl_v.set_text(f'{v:.3f} V')
                    lbl_i.set_text(f'{i:.3f} A')
                    lbl_p.set_text(f'{p:.3f} W')
                    lbl_pf.set_text(f'{pf:.3f}')
                    lbl_f.set_text(f'{f:.3f} Hz')
                    lbl_peak.set_text(f'{peak:.3f} A')

                    if out_st != state['out_state']:
                        state['out_state'] = out_st
                        if out_st == '1':
                            btn_out.set_text('Выключить выход'); btn_out.props('color=red')
                        else:
                            btn_out.set_text('Включить выход'); btn_out.props('color=green')

                    if state['timer_running']:
                        state['elapsed'] = time.time() - state['timer_start']
                        lbl_timer.set_text(f"{state['elapsed']:.1f}")
                        state['log_data'].append(
                            (f"{state['elapsed']:.1f}", f"{v:.4f}", f"{i:.4f}",
                             f"{p:.4f}", f"{pf:.3f}", f"{peak:.4f}"))
                        if len(state['log_data']) > MAX_LOG_ROWS:
                            # не даём логу расти бесконечно — срезаем старые пачкой
                            del state['log_data'][:10_000]

                    state['times'].append(time.strftime('%H:%M:%S'))
                    state['volts'].append(v); state['currs'].append(i)
                    state['powers'].append(p); state['pfs'].append(pf)
                    state['peaks'].append(peak)
                    for lst in [state['times'], state['volts'], state['currs'],
                                state['powers'], state['pfs'], state['peaks']]:
                        if len(lst) > 60:
                            lst.pop(0)

                    if state['volts']:
                        chart_v.options['title']['text'] = (
                            f"Напряжение (V) | Max: {max(state['volts']):.3f} {{red|▲}} "
                            f"| Min: {min(state['volts']):.3f} {{blue|▼}}")
                        chart_v.options['xAxis']['data'] = state['times']
                        chart_v.options['series'][0]['data'] = state['volts']
                        chart_v.update()
                    if state['currs']:
                        chart_i.options['title']['text'] = (
                            f"Ток (A) | RMS Max: {max(state['currs']):.3f} {{red|▲}} "
                            f"| Peak Max: {max(state['peaks']):.3f} {{red|▲}}")
                        chart_i.options['xAxis']['data'] = state['times']
                        chart_i.options['series'][0]['data'] = state['currs']
                        chart_i.options['series'][1]['data'] = state['peaks']
                        chart_i.update()
                    if state['powers']:
                        chart_p.options['title']['text'] = (
                            f"Мощность (W) | Max: {max(state['powers']):.3f} {{red|▲}} "
                            f"| Min: {min(state['powers']):.3f} {{blue|▼}}")
                        chart_p.options['xAxis']['data'] = state['times']
                        chart_p.options['series'][0]['data'] = state['powers']
                        chart_p.update()
                    if state['pfs']:
                        chart_pf.options['title']['text'] = (
                            f"Коэффициент мощности (PF) | Max: {max(state['pfs']):.3f} {{red|▲}} "
                            f"| Min: {min(state['pfs']):.3f} {{blue|▼}}")
                        chart_pf.options['xAxis']['data'] = state['times']
                        chart_pf.options['series'][0]['data'] = state['pfs']
                        chart_pf.update()
                else:
                    status_led.classes(remove='text-gray-400 text-green-500', add='text-red-500')
                    if dev.is_pingable:
                        status_txt.set_text("⚠ Ping OK, TCP завис (Перезагрузите прибор)")
                    else:
                        status_txt.set_text("🔌 Прибор выключен или грузится...")

                await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            return

    async def load_initial_settings():
        await asyncio.sleep(0.3)
        if not state['running'] or state.get('settings_loaded'):
            return
        try:
            v, f, c = await asyncio.to_thread(dev.get_settings)
        except Exception:
            return
        if state.get('settings_loaded'):
            return
        state['settings_loaded'] = True
        if v and v != "ERR":
            in_v.value = v
        if f and f != "ERR":
            in_f.value = f
        if c and c != "ERR":
            in_c.value = c

    btn_apply.on('click', apply_settings)
    btn_out.on('click', toggle_out)
    btn_timer.on('click', toggle_timer)
    btn_reset_timer.on('click', reset_timer)
    btn_export.on('click', export_csv)

    poll_task = asyncio.create_task(poll_device())
    ui.timer(0.1, load_initial_settings, once=True)

    def _stop():
        state['running'] = False
        try:
            poll_task.cancel()
        except Exception:
            pass

        try:
            asyncio.create_task(asyncio.to_thread(dev.set_local))
        except Exception:
            pass

    ui.context.client.on_disconnect(_stop)
