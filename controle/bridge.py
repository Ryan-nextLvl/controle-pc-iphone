"""Ponte entre o WebSocket do celular e o VNC já autenticado."""
import asyncio
import time

from fastapi import WebSocket, WebSocketDisconnect

from controle.rfb import VERSION

NO_SESSION, BAD_ORIGIN, NO_VNC = 4401, 4403, 4502
# Tipos de mensagem que provam que há alguém usando: tecla, ponteiro e tecla estendida.
# Pedidos de atualização de tela (3) são automáticos e não renovam a sessão.
_USER_INPUT = {4, 5, 255}
_CHECK_EVERY = 0.2


async def _fake_handshake(ws: WebSocket) -> bytes:
    """Para o navegador somos um VNC sem senha: a senha real nunca sai do PC."""
    buffer = b""

    async def read(size: int) -> None:
        nonlocal buffer
        while len(buffer) < size:
            buffer += await ws.receive_bytes()
        buffer = buffer[size:]

    await ws.send_bytes(VERSION)
    await read(len(VERSION))
    await ws.send_bytes(b"\x01\x01")  # um tipo de segurança: nenhum
    await read(1)
    await ws.send_bytes(b"\0\0\0\0")
    return buffer


class FrameTimer:
    """Mede cada imagem: pedido do celular -> primeiro byte do PC -> próximo pedido.

    Só tempos e tamanhos; nada do conteúdo da tela.
    """

    def __init__(self):
        self.pc, self.cycle, self.sizes = [], [], []
        self._asked = self._first = None
        self._bytes = 0

    def request(self, now: float) -> None:
        if self._asked is not None and self._first is not None:
            self.cycle.append(now - self._asked)
            self.sizes.append(self._bytes)
        self._asked, self._first, self._bytes = now, None, 0

    def reply(self, now: float, size: int) -> None:
        if self._asked is None:
            return
        if self._first is None:
            self._first = now
            self.pc.append(now - self._asked)
        self._bytes += size

    def summary(self) -> str:
        def mid_p90(values, scale):
            ordered = sorted(values) or [0]
            pick = lambda q: ordered[min(len(ordered) - 1, int(q * len(ordered)))] * scale
            return f"{pick(0.5):.0f}/{pick(0.9):.0f}"

        return (f"screen_stats quadros={len(self.cycle)} pc_ms={mid_p90(self.pc, 1000)} "
                f"ciclo_ms={mid_p90(self.cycle, 1000)} kb={mid_p90(self.sizes, 1 / 1024)}")


async def relay(ws: WebSocket, reader, writer, sessions, token: str, timer: FrameTimer | None = None) -> int | None:
    """Repassa os bytes; devolve o código de fechamento (None se o celular saiu)."""

    async def phone_to_pc(pending: bytes):
        writer.write(pending)
        while True:
            data = await ws.receive_bytes()
            if not sessions.valid(token):
                return NO_SESSION
            if data and data[0] in _USER_INPUT:
                sessions.touch(token)
            elif timer and data[:1] == b"":  # pedido de imagem
                timer.request(time.perf_counter())
            writer.write(data)
            await writer.drain()

    async def pc_to_phone():
        while data := await reader.read(65536):
            if not sessions.valid(token):
                return NO_SESSION
            if timer:
                timer.reply(time.perf_counter(), len(data))
            await ws.send_bytes(data)
        return NO_VNC

    async def watch_session():
        while sessions.valid(token):
            await asyncio.sleep(_CHECK_EVERY)
        return NO_SESSION

    tasks = []
    try:
        async with asyncio.timeout(10):
            pending = await _fake_handshake(ws)
        tasks = [asyncio.create_task(c) for c in (phone_to_pc(pending), pc_to_phone(), watch_session())]
        for task in tasks:  # marca a exceção como lida, mesmo a de quem terminou junto
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        return done.pop().result()
    except (WebSocketDisconnect, TimeoutError, KeyError):  # KeyError: mensagem de texto
        return None
    except OSError:
        return NO_VNC
    finally:
        for task in tasks:
            task.cancel()  # sem await: preserva o cancelamento original do servidor
        writer.close()
