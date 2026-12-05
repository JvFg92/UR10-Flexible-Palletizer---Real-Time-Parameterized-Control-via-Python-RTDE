"""Cliente RTDE v2 puro em Python para Universal Robots (porta TCP 30004).

Implementa negociação de protocolo v2, cadastro de receitas de entrada e saída
e recepção contínua em thread dedicada para telemetria sem latência acumulada.
"""

from __future__ import annotations

import socket
import struct
import threading
import time
from typing import Any

# Códigos de comando do protocolo RTDE v2 (Universal Robots)
RTDE_REQUEST_PROTOCOL_VERSION = 86  # 'V'
RTDE_TEXT_MESSAGE = 77              # 'M'
RTDE_DATA_PACKAGE = 85              # 'U'
RTDE_CONTROL_PACKAGE_SETUP_OUTPUTS = 79  # 'O'
RTDE_CONTROL_PACKAGE_SETUP_INPUTS = 73   # 'I'
RTDE_CONTROL_PACKAGE_START = 83     # 'S'
RTDE_CONTROL_PACKAGE_PAUSE = 80     # 'P'

_TYPE_SPECS: dict[str, tuple[str, int]] = {
    "BOOL": ("B", 1),
    "UINT8": ("B", 1),
    "UINT32": ("I", 1),
    "UINT64": ("Q", 1),
    "INT32": ("i", 1),
    "DOUBLE": ("d", 1),
    "VECTOR3D": ("3d", 3),
    "VECTOR6D": ("6d", 6),
    "VECTOR6INT32": ("6i", 6),
    "VECTOR6UINT32": ("6I", 6),
}


class RTDEError(RuntimeError):
    """Exceção levantada em falhas de negociação ou comunicação RTDE."""


class _Recipe:
    """Representa uma receita binária de entrada ou saída RTDE."""

    def __init__(self, recipe_id: int, names: list[str], types: list[str]) -> None:
        self.recipe_id = recipe_id
        self.names = names
        self.types = types
        fmt_parts: list[str] = [">"]
        for name, typ in zip(names, types):
            if typ not in _TYPE_SPECS:
                raise RTDEError(f"Variável RTDE inválida '{name}': status '{typ}'.")
            fmt_parts.append(_TYPE_SPECS[typ][0])
        self.struct = struct.Struct("".join(fmt_parts))

    def pack(self, values: dict[str, Any]) -> bytes:
        flat: list[Any] = []
        for name, typ in zip(self.names, self.types):
            val = values[name]
            _, arity = _TYPE_SPECS[typ]
            if arity == 1:
                flat.append(int(bool(val)) if typ == "BOOL" else val)
            else:
                flat.extend(val)
        return struct.pack(">B", self.recipe_id) + self.struct.pack(*flat)

    def unpack(self, payload: bytes) -> dict[str, Any]:
        raw = self.struct.unpack(payload)
        decoded: dict[str, Any] = {}
        idx = 0
        for name, typ in zip(self.names, self.types):
            _, arity = _TYPE_SPECS[typ]
            if arity == 1:
                val = raw[idx]
                decoded[name] = bool(val) if typ == "BOOL" else val
            else:
                decoded[name] = tuple(raw[idx : idx + arity])
            idx += arity
        return decoded


class RTDEClient:
    """Cliente bidirecional RTDE v2 com leitura assíncrona em segundo plano."""

    def __init__(self, host: str = "127.0.0.1", port: int = 30004, timeout: float = 2.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._tx_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._rx_thread: threading.Thread | None = None
        self._output_recipes: dict[int, _Recipe] = {}
        self._input_recipes: dict[int, _Recipe] = {}
        self._latest_state: dict[str, Any] = {}
        self._started = False

    def __enter__(self) -> "RTDEClient":
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def connect(self) -> None:
        """Abre a conexão TCP na porta 30004 e negocia RTDE protocolo v2."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(self.timeout)
        sock.connect((self.host, self.port))
        self._sock = sock

        self._send_packet(RTDE_REQUEST_PROTOCOL_VERSION, struct.pack(">H", 2))
        payload = self._wait_for_cmd(RTDE_REQUEST_PROTOCOL_VERSION)
        if not payload or payload[0] != 1:
            raise RTDEError("Controlador recusou a versão 2 do protocolo RTDE.")

    def setup_outputs(self, variables: list[str], frequency: float = 25.0) -> int:
        """Registra uma receita de saída (URSim -> Python) com taxa ``frequency`` Hz."""
        payload = struct.pack(">d", float(frequency)) + ",".join(variables).encode("utf-8")
        self._send_packet(RTDE_CONTROL_PACKAGE_SETUP_OUTPUTS, payload)
        resp = self._wait_for_cmd(RTDE_CONTROL_PACKAGE_SETUP_OUTPUTS)
        recipe_id = resp[0]
        types = resp[1:].decode("utf-8").split(",")
        recipe = _Recipe(recipe_id, variables, types)
        self._output_recipes[recipe_id] = recipe
        return recipe_id

    def setup_inputs(self, variables: list[str]) -> int:
        """Registra uma receita de entrada (Python -> URSim) e retorna seu ``recipe_id``."""
        payload = ",".join(variables).encode("utf-8")
        self._send_packet(RTDE_CONTROL_PACKAGE_SETUP_INPUTS, payload)
        resp = self._wait_for_cmd(RTDE_CONTROL_PACKAGE_SETUP_INPUTS)
        recipe_id = resp[0]
        types = resp[1:].decode("utf-8").split(",")
        recipe = _Recipe(recipe_id, variables, types)
        self._input_recipes[recipe_id] = recipe
        return recipe_id

    def start(self) -> None:
        """Inicia o streaming de dados RTDE e a thread de leitura contínua."""
        self._send_packet(RTDE_CONTROL_PACKAGE_START, b"")
        resp = self._wait_for_cmd(RTDE_CONTROL_PACKAGE_START)
        if not resp or resp[0] != 1:
            raise RTDEError("Controlador recusou iniciar a sincronização RTDE.")
        self._started = True
        self._stop_event.clear()
        self._rx_thread = threading.Thread(target=self._rx_loop, name="rtde-rx", daemon=True)
        self._rx_thread.start()

    def send_inputs(self, recipe_id: int, values: dict[str, Any]) -> None:
        """Envia imediatamente um pacote de entrada RTDE para o controlador."""
        recipe = self._input_recipes[recipe_id]
        self._send_packet(RTDE_DATA_PACKAGE, recipe.pack(values))

    def get_state(self, wait_timeout: float = 0.0) -> dict[str, Any]:
        """Retorna uma cópia do último pacote de telemetria recebido."""
        deadline = time.monotonic() + wait_timeout
        while True:
            with self._state_lock:
                if self._latest_state or time.monotonic() >= deadline:
                    return dict(self._latest_state)
            time.sleep(0.01)

    def close(self) -> None:
        """Pausa a sincronização, encerra a thread de leitura e fecha o socket."""
        self._stop_event.set()
        if self._sock is not None and self._started:
            try:
                self._send_packet(RTDE_CONTROL_PACKAGE_PAUSE, b"")
            except OSError:
                pass
        if self._rx_thread is not None and self._rx_thread.is_alive():
            self._rx_thread.join(timeout=1.0)
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        self._started = False

    def _send_packet(self, cmd: int, payload: bytes) -> None:
        if self._sock is None:
            raise RTDEError("Socket RTDE não está conectado.")
        header = struct.pack(">HB", 3 + len(payload), cmd)
        with self._tx_lock:
            self._sock.sendall(header + payload)

    def _recv_exact(self, n: int) -> bytes:
        assert self._sock is not None
        chunks = bytearray()
        while len(chunks) < n:
            part = self._sock.recv(n - len(chunks))
            if not part:
                raise RTDEError("Conexão RTDE encerrada pelo controlador.")
            chunks.extend(part)
        return bytes(chunks)

    def _recv_packet(self) -> tuple[int, bytes]:
        header = self._recv_exact(3)
        size, cmd = struct.unpack(">HB", header)
        payload = self._recv_exact(size - 3) if size > 3 else b""
        return cmd, payload

    def _wait_for_cmd(self, expected_cmd: int) -> bytes:
        while True:
            cmd, payload = self._recv_packet()
            if cmd == expected_cmd:
                return payload

    def _rx_loop(self) -> None:
        assert self._sock is not None
        self._sock.settimeout(0.5)
        while not self._stop_event.is_set():
            try:
                cmd, payload = self._recv_packet()
            except socket.timeout:
                continue
            except (OSError, RTDEError):
                break

            if cmd == RTDE_DATA_PACKAGE and payload:
                recipe_id = payload[0]
                recipe = self._output_recipes.get(recipe_id)
                if recipe is not None:
                    decoded = recipe.unpack(payload[1:])
                    with self._state_lock:
                        self._latest_state.update(decoded)


def send_urscript(host: str, script_text: str, port: int = 30002, timeout: float = 2.0) -> None:
    """Envia um arquivo URScript para execução imediata via Secondary Interface (30002).

    Envolve automaticamente o script em uma função principal para manter a mesma
    compatibilidade de arquivos usados via ``Script -> File`` no Polyscope (.urp).
    """
    indented = "\n".join(f"  {line}" if line.strip() else "" for line in script_text.splitlines())
    wrapped = f"def rtde_remote_program():\n{indented}\nend\n"
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(wrapped.encode("utf-8"))
