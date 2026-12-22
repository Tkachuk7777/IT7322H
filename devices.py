# devices.py
# =====================================================================
# КЛАССЫ ПРИБОРОВ + ГЛОБАЛЬНЫЕ РЕСУРСЫ
# =====================================================================
import socket
import time
import threading
import subprocess
import logging
from collections import deque

# =====================================================================
# ЛОГИРОВАНИЕ
# =====================================================================
class WebLogHandler(logging.Handler):
    def __init__(self, maxlen=100):
        super().__init__()
        self.log_buffer = deque(maxlen=maxlen)
        self.formatter = logging.Formatter(
            '%(asctime)s | %(levelname)s | %(message)s', datefmt='%H:%M:%S'
        )

    def emit(self, record):
        self.log_buffer.append((self.format(record), record.levelname))


logger = logging.getLogger("ITECH")
logger.setLevel(logging.INFO)
web_handler = WebLogHandler()
file_handler = logging.FileHandler("itech_diagnostics.log", encoding="utf-8")
file_handler.setFormatter(logging.Formatter('%(asctime)s | %(levelname)s | %(message)s'))
logger.addHandler(web_handler)
logger.addHandler(file_handler)

# =====================================================================
# БАЗОВЫЙ КЛАСС
# =====================================================================
class BaseDevice:
    def __init__(self, dev_id, name, host, port):
        self.id = dev_id
        self.name = name
        self.host = host
        self.port = port
        self.is_online = False
        self.is_pingable = False
        self.scpi_lock = threading.RLock()

    def _check_ping(self):
        try:
            res = subprocess.run(
                ["ping", "-c", "1", "-W", "1", self.host],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=2,
            )
            self.is_pingable = (res.returncode == 0)
            return self.is_pingable
        except Exception:
            self.is_pingable = False
            return False

    def get_settings(self): raise NotImplementedError
    def get_measurements(self): raise NotImplementedError
    def apply_settings(self, *args, **kwargs): raise NotImplementedError
    def toggle_output(self, current_state): raise NotImplementedError


# =====================================================================
# ITECH IT7322H (источник питания, односокетный)
# =====================================================================
class ITECH_IT7322H(BaseDevice):
    def send_scpi(self, cmd, expect_response=True, retries=2):
        with self.scpi_lock:
            for attempt in range(retries):
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                        s.settimeout(1.5)
                        s.connect((self.host, self.port))
                        time.sleep(0.15)            # прибору нужно время после connect
                        s.sendall((cmd + '\n').encode('ascii'))
                        if expect_response:
                            time.sleep(0.15)        # и после send
                            resp = s.recv(1024).decode('ascii', errors='ignore').strip()
                            return resp
                        return "OK"
                except Exception as e:
                    if attempt == retries - 1:
                        logger.warning(f"[{self.id}] Сбой на команде '{cmd}': {e}")
                        return "ERR"
                    time.sleep(0.3)                 # дать прибору закрыть сокет
            return "ERR"

    def get_settings(self):
        v = self.send_scpi("VOLT?")
        time.sleep(0.15)
        f = self.send_scpi("FREQ?")
        time.sleep(0.15)
        c = self.send_scpi("CONF:PROT:CURR:RMS?")
        return v, f, c

    def get_measurements(self):
        with self.scpi_lock:
            volt = self.send_scpi('MEAS:VOLT:AC?')
            time.sleep(0.15)
            curr = self.send_scpi('MEAS:CURR:AC?')
            time.sleep(0.15)
            powr = self.send_scpi('MEAS:POW?')
            time.sleep(0.15)
            pf = self.send_scpi('MEAS:POW:PFAC?')
            time.sleep(0.15)
            out_state = self.send_scpi('OUTP?')
            err = self.send_scpi('SYST:ERR?')

            # Не критичные команды — раз в 3 цикла (чтобы не дёргать прибор)
            if not hasattr(self, '_cycle'):
                self._cycle = 0
            self._cycle += 1
            if self._cycle % 3 == 0:
                freq = self.send_scpi('MEAS:FREQ?')
                time.sleep(0.15)
                peak = self.send_scpi('MEAS:CURR:PEAK?')
            else:
                freq = getattr(self, '_last_freq', '0')
                peak = getattr(self, '_last_peak', '0')
            if freq and freq != "ERR":
                self._last_freq = freq
            if peak and peak != "ERR":
                self._last_peak = peak

            if "ERR" in (volt, curr, powr, pf, freq, peak, out_state):
                self.is_online = False
                return None, err

            self.is_online = True
            try:
                return (float(volt), float(curr), float(powr), float(pf),
                        float(freq), float(peak), out_state), err
            except ValueError:
                self.is_online = False
                return None, err

    def apply_settings(self, v, f, c):
        with self.scpi_lock:
            self.send_scpi("*CLS", expect_response=False)
            time.sleep(0.15)
            self.send_scpi("SYST:REM", expect_response=False)
            time.sleep(0.2)
            self.send_scpi(f"VOLT {v}", expect_response=False)
            time.sleep(0.15)
            self.send_scpi(f"FREQ {f}", expect_response=False)
            time.sleep(0.15)
            self.send_scpi(f"CONF:PROT:CURR:RMS {c}", expect_response=False)
            time.sleep(0.15)
            err = self.send_scpi("SYST:ERR?")
            time.sleep(0.15)
            self.send_scpi("SYST:LOC", expect_response=False)
            return err

    def toggle_output(self, current_state):
        with self.scpi_lock:
            self.send_scpi("*CLS", expect_response=False)
            time.sleep(0.15)
            self.send_scpi("SYST:REM", expect_response=False)
            time.sleep(0.2)
            cmd = "OUTP 0" if current_state == "1" else "OUTP 1"
            self.send_scpi(cmd, expect_response=False)
            time.sleep(0.3)                     # прибору нужно время переключить реле
            err = self.send_scpi("SYST:ERR?")
            time.sleep(0.15)
            self.send_scpi("SYST:LOC", expect_response=False)
            return err

    def set_local(self):
        """Вернуть прибор в локальный режим (выйти из SYST:REM)."""
        with self.scpi_lock:
            return self.send_scpi("SYST:LOC", expect_response=False)


# =====================================================================
# ITECH IT8513B+ (электронная нагрузка) — НЕ ТРОГАЕМ
# =====================================================================
class ITECH_IT8513B(BaseDevice):
    def __init__(self, dev_id, name, host, port=4001):
        super().__init__(dev_id, name, host, port)
        self.sock = None
        self.input_on = False
        self.mode = "CC"

    def _drop_socket(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
        self.is_online = False

    def connect(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(1.5)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            self.sock.connect((self.host, self.port))
            self._send_raw("*CLS")
            self._send_raw("SYST:REM")
            self._send_raw("VOLT:OFF 0")
            self._send_raw("VOLT:ON 0.1")
            self.is_online = True
            logger.info(f"[{self.id}] Подключено к {self.host}:{self.port}")
            return True
        except Exception as e:
            self._drop_socket()
            logger.warning(f"[{self.id}] Ошибка подключения: {e}")
            return False

    def disconnect(self):
        if self.sock:
            try:
                self._send_raw("INP OFF")
                self._send_raw("SYST:LOC")
            except Exception:
                pass
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None
        self.is_online = False

    def _send_raw(self, cmd):
        if not self.sock:
            return None
        try:
            self.sock.sendall((cmd + '\n').encode('ascii'))
            time.sleep(0.05)
            if cmd.endswith('?'):
                return self.sock.recv(1024).decode('ascii', errors='ignore').strip()
            return True
        except (OSError, socket.timeout) as e:
            logger.warning(f"[{self.id}] Сбой сети на команде '{cmd}': {e}")
            self._drop_socket()
            return None

    def get_settings(self):
        with self.scpi_lock:
            if not self.sock:
                self.connect()
            try:
                func = self._send_raw("SOUR:FUNC?")
                if func:
                    self.mode = {"CURR": "CC", "VOLT": "CV",
                                 "POW": "CW", "RES": "CR"}.get(func.upper(), "CC")
                cmd_map = {"CC": "SOUR:CURR?", "CV": "SOUR:VOLT?",
                           "CW": "SOUR:POW?", "CR": "SOUR:RES?"}
                val_str = self._send_raw(cmd_map[self.mode])
                inp = self._send_raw("INP?")
                self.input_on = (inp == "1")
                val = float(val_str) if val_str else 0.0
                return self.mode, val, self.input_on
            except Exception:
                return "CC", 0.0, False

    def apply_settings(self, mode, value):
        with self.scpi_lock:
            if not self.sock and not self.connect():
                return "ERR: no connection"
            try:
                self._send_raw("INP OFF")
                time.sleep(0.3)
                func_map = {"CC": "CURR", "CV": "VOLT", "CW": "POW", "CR": "RES"}
                self._send_raw(f"SOUR:FUNC {func_map[mode]}")
                self._send_raw(f"SOUR:{func_map[mode]} {value}")
                time.sleep(0.2)
                if self.input_on:
                    self._send_raw("INP ON")
                self.mode = mode
                err = self._send_raw("SYST:ERR?")
                return err or "0,No error"
            except Exception as e:
                self._drop_socket()
                return f"ERR: {e}"

    def get_measurements(self):
        with self.scpi_lock:
            if not self.sock and not self.connect():
                self.is_online = False
                return None, "no connection"
            try:
                v_str = self._send_raw("MEAS:VOLT?")
                i_str = self._send_raw("MEAS:CURR?")
                p_str = self._send_raw("MEAS:POW?")
                if not (v_str and i_str and p_str):
                    self._drop_socket()
                    return None, "empty response"
                self.is_online = True
                return (float(v_str), float(i_str), float(p_str)), "0,No error"
            except ValueError:
                self.is_online = False
                return None, "parse error"
            except Exception as e:
                self._drop_socket()
                return None, str(e)

    def toggle_output(self, current_state):
        with self.scpi_lock:
            if not self.sock and not self.connect():
                return "ERR: no connection"
            try:
                new_state = (current_state != "1")
                self._send_raw("INP ON" if new_state else "INP OFF")
                self.input_on = new_state
                err = self._send_raw("SYST:ERR?")
                return err or "0,No error"
            except Exception as e:
                self._drop_socket()
                return f"ERR: {e}"

    def clear_protections(self):
        with self.scpi_lock:
            if not self.sock and not self.connect():
                return "ERR: no connection"
            try:
                self._send_raw("INP OFF")
                self._send_raw("*CLS")
                self._send_raw("VOLT:OFF 0")
                self._send_raw("VOLT:ON 0.1")
                self.input_on = False
                return "0,No error"
            except Exception as e:
                return f"ERR: {e}"


# =====================================================================
# ФАБРИКА
# =====================================================================
from config import DEVICES

TYPE_MAP = {
    "itech":   ITECH_IT7322H,
    "it8513b": ITECH_IT8513B,
}

devices = {}
for dev_id, cfg in DEVICES.items():
    cls = TYPE_MAP.get(cfg["type"])
    if cls is None:
        logger.error(f"Неизвестный тип прибора '{cfg['type']}' для {dev_id}")
        continue
    devices[dev_id] = cls(dev_id, cfg["name"], cfg["host"], cfg.get("port", 30000))
