# pages_it8513b.py
# =====================================================================
# СТРАНИЦА ПРИБОРА ITECH IT8513B+
# =====================================================================
from nicegui import ui
import asyncio
import time
import csv
import io
from devices import web_handler


def build_it8513b_panel(dev):
    MAX_LOG_ROWS = 100_000
    state = {
        'running': True, 'polling': False,
        'timer_running': False, 'timer_start': 0, 'elapsed': 0.0,
        'log_data': [], 'out_state': '0', 'mode': 'CC',
        'times': [], 'volts': [], 'currs': [], 'powers': [],
    }
    UNIT_MAP = {'CC': 'A', 'CV': 'V', 'CW': 'W', 'CR': 'Ω'}

    with ui.row().classes('w-full items-center bg-gray-100 p-2 rounded mb-4'):
        ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props('flat round')
        ui.label(dev.name).classes('text-2xl font-bold ml-2')
        status_led = ui.icon('circle', size='1.2rem').classes('ml-auto text-gray-400')
        status_txt = ui.label('Ожидание...').classes('ml-2 text-sm text-gray-500')
        ui.button('Перезагрузить', icon='refresh',
                  on_click=lambda: ui.navigate.reload()).props('flat color=orange ml-4')

    with ui.row().classes('w-full no-wrap gap-4'):
        with ui.column().classes('w-2/3 gap-4'):
            with ui.card().classes('w-full'):
                ui.label('⚙ Управление нагрузкой') \
                    .classes('text-md font-bold text-blue-7 mb-2')
                with ui.row().classes('items-center gap-4 mb-2'):
                    ui.label('Режим:').classes('font-bold')
                    mode_radio = ui.radio(
                        {'CC': 'CC (Ток)', 'CV': 'CV (Напряжение)',
                         'CW': 'CW (Мощность)', 'CR': 'CR (Сопротивление)'},
                        value='CC',
                    ).props('inline')
                with ui.row().classes('items-end gap-4'):
                    in_val = ui.input('Уставка (А)', value="0.20").classes('w-32')
                    btn_apply = ui.button('ПРИМЕНИТЬ', color='blue')
                    btn_out = ui.button('Включить вход', color='green').classes('ml-auto')
                    btn_reset = ui.button('СБРОС ЗАЩИТ', icon='shield',
                                          color='orange').props('flat')

            with ui.row().classes('w-full justify-around items-center bg-gray-50 p-3 rounded shadow-sm'):
                lbl_v = ui.label('0.000 V').classes('text-3xl text-blue-6 font-mono font-bold')
                lbl_i = ui.label('0.000 A').classes('text-3xl text-red-6 font-mono font-bold')
                lbl_p = ui.label('0.000 W').classes('text-3xl text-green-6 font-mono font-bold')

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
            chart_i = create_chart("Ток (A)", "#f44336")
            chart_p = create_chart("Мощность (W)", "#4caf50")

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

    def on_mode_change():
        in_val.props(f'label=Уставка ({UNIT_MAP[mode_radio.value]})')

    mode_radio.on_value_change(lambda _: on_mode_change())

    async def apply_settings():
        try:
            val = float(in_val.value.replace(',', '.'))
        except ValueError:
            ui.notify('Введите корректное число', type='negative')
            return
        m = mode_radio.value
        btn_apply.disable()
        try:
            res = await asyncio.to_thread(dev.apply_settings, m, val)
            if (res or "").startswith("0,"):
                ui.notify(f'Уставка {m}={val} применена', type='positive')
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
            if (res or "").startswith("0,"):
                state['out_state'] = '0' if state['out_state'] == '1' else '1'
                if state['out_state'] == '1':
                    btn_out.set_text('Выключить вход'); btn_out.props('color=red')
                else:
                    btn_out.set_text('Включить вход'); btn_out.props('color=green')
            else:
                ui.notify(f'Ошибка: {res}', type='negative')
        except Exception as e:
            ui.notify(f'Ошибка: {e}', type='negative')
        finally:
            btn_out.enable()

    async def do_reset():
        btn_reset.disable()
        try:
            res = await asyncio.to_thread(dev.clear_protections)
            state['out_state'] = '0'
            btn_out.set_text('Включить вход'); btn_out.props('color=green')
            ok = bool((res or "").startswith("0,"))
            ui.notify('Защиты сброшены' if ok else f'Ошибка: {res}',
                      type='positive' if ok else 'negative')
        except Exception as e:
            ui.notify(f'Ошибка: {e}', type='negative')
        finally:
            btn_reset.enable()

    def toggle_timer():
        if state['timer_running']:
            state['timer_running'] = False
            btn_timer.props('icon=play_arrow color=green')
        else:
            if state['elapsed'] == 0.0:
                state['log_data'] = []
                state['times'], state['volts'], state['currs'], state['powers'] = [], [], [], []
            state['timer_running'] = True
            state['timer_start'] = time.time() - state['elapsed']
            btn_timer.props('icon=pause color=orange')

    def reset_timer():
        state['timer_running'] = False
        state['elapsed'] = 0.0
        lbl_timer.set_text('0.0')
        btn_timer.props('icon=play_arrow color=green')
        state['log_data'] = []
        state['times'], state['volts'], state['currs'], state['powers'] = [], [], [], []
        for c in [chart_v, chart_i, chart_p]:
            c.options['xAxis']['data'] = []
            c.options['series'][0]['data'] = []
            c.update()

    def export_csv():
        if not state['log_data']:
            ui.notify('Нет данных для экспорта', type='warning')
            return
        output = io.StringIO()
        output.write('\ufeff')
        writer = csv.writer(output, delimiter=';')
        writer.writerow(["Время (сек)", "Напряжение (В)", "Ток (А)", "Мощность (Вт)"])
        for row in state['log_data']:
            writer.writerow(row)
        ui.download(output.getvalue().encode('utf-8'), 'it8513b_data.csv')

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
                        asyncio.shield(poll_fut), timeout=10.0)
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

                if err and not err.startswith("0,"):
                    lbl_sys_err.set_text(err)
                    lbl_sys_err.classes(remove='text-green-400', add='text-red-500')
                else:
                    lbl_sys_err.set_text("0, No error")
                    lbl_sys_err.classes(remove='text-red-500', add='text-green-400')

                if data:
                    status_led.classes(remove='text-gray-400 text-red-500', add='text-green-500')
                    status_txt.set_text(f"Онлайн | {time.strftime('%H:%M:%S')}")
                    v, i, p = data
                    lbl_v.set_text(f'{v:.3f} V')
                    lbl_i.set_text(f'{i:.3f} A')
                    lbl_p.set_text(f'{p:.3f} W')

                    if state['timer_running']:
                        state['elapsed'] = time.time() - state['timer_start']
                        lbl_timer.set_text(f"{state['elapsed']:.1f}")
                        state['log_data'].append(
                            (f"{state['elapsed']:.1f}", f"{v:.4f}",
                             f"{i:.4f}", f"{p:.4f}"))
                        if len(state['log_data']) > MAX_LOG_ROWS:
                            # не даём логу расти бесконечно — срезаем старые пачкой
                            del state['log_data'][:10_000]

                    state['times'].append(time.strftime('%H:%M:%S'))
                    state['volts'].append(v); state['currs'].append(i)
                    state['powers'].append(p)
                    for lst in [state['times'], state['volts'],
                                state['currs'], state['powers']]:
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
                            f"Ток (A) | Max: {max(state['currs']):.3f} {{red|▲}} "
                            f"| Min: {min(state['currs']):.3f} {{blue|▼}}")
                        chart_i.options['xAxis']['data'] = state['times']
                        chart_i.options['series'][0]['data'] = state['currs']
                        chart_i.update()
                    if state['powers']:
                        chart_p.options['title']['text'] = (
                            f"Мощность (W) | Max: {max(state['powers']):.3f} {{red|▲}} "
                            f"| Min: {min(state['powers']):.3f} {{blue|▼}}")
                        chart_p.options['xAxis']['data'] = state['times']
                        chart_p.options['series'][0]['data'] = state['powers']
                        chart_p.update()
                else:
                    status_led.classes(remove='text-gray-400 text-green-500', add='text-red-500')
                    if dev.is_pingable:
                        status_txt.set_text("⚠ Ping OK, TCP завис (проверьте кабель/порт)")
                    else:
                        status_txt.set_text("🔌 Прибор выключен или не в сети...")

                await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            return

    async def load_initial_settings():
        await asyncio.sleep(0.3)
        if not state['running']:
            return
        try:
            m, v, inp = await asyncio.to_thread(dev.get_settings)
        except Exception:
            return
        state['mode'] = m
        state['out_state'] = '1' if inp else '0'
        mode_radio.value = m
        in_val.value = f"{v:.2f}" if v else "0.20"
        in_val.props(f'label=Уставка ({UNIT_MAP[m]})')
        if state['out_state'] == '1':
            btn_out.set_text('Выключить вход'); btn_out.props('color=red')
        else:
            btn_out.set_text('Включить вход'); btn_out.props('color=green')

    btn_apply.on('click', apply_settings)
    btn_out.on('click', toggle_out)
    btn_reset.on('click', do_reset)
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

    ui.context.client.on_disconnect(_stop)
