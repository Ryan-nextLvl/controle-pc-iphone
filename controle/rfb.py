"""O mínimo do protocolo RFB para o servidor se autenticar no VNC local."""
import asyncio

from Crypto.Cipher import DES

VERSION = b"RFB 003.008\n"
_VNC_AUTH = 2


def vnc_response(password: str, challenge: bytes) -> bytes:
    raw = password.encode("latin-1")[:8].ljust(8, b"\0")
    # Peculiaridade do VNC: os bits de cada byte da chave vão invertidos.
    key = bytes(int(f"{byte:08b}"[::-1], 2) for byte in raw)
    return DES.new(key, DES.MODE_ECB).encrypt(challenge)


async def _authenticate(reader, writer, password: str) -> None:
    await reader.readexactly(len(VERSION))
    writer.write(VERSION)
    count = (await reader.readexactly(1))[0]
    if _VNC_AUTH not in await reader.readexactly(count):
        raise ConnectionError("o VNC não oferece autenticação por senha")
    writer.write(bytes([_VNC_AUTH]))
    writer.write(vnc_response(password, await reader.readexactly(16)))
    if await reader.readexactly(4) != b"\0\0\0\0":
        raise ConnectionError("o VNC recusou a senha")


async def connect(addr, password: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    async with asyncio.timeout(10):
        reader, writer = await asyncio.open_connection(*addr)
        try:
            await _authenticate(reader, writer, password)
        except BaseException:
            writer.close()
            raise
    return reader, writer
