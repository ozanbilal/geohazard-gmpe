"""Servisi başlatır: ``python -m gmpe_service.serve``.

Railway'de özel ağ IPv6, sağlık denetimi IPv4'tür; dinleyen soket ikisini de kabul etmelidir.
uvicorn tek süreçte (``--workers 1``) soketi asyncio'ya açtırır ve asyncio IPv6 soketine
``IPV6_V6ONLY`` koyar: ``::`` yalnız IPv6 dinler, IPv4 sağlık denetimi düşer. Çok süreçli yolda
uvicorn soketi kendisi açar ve bu bayrağı koymaz (eski 2 işçili düzen bu yüzden çalışıyordu). Tek
süreçte soketi burada açıp ``IPV6_V6ONLY=0`` ile çift yığın dinleriz.
"""

from __future__ import annotations

import os
import socket

import uvicorn


def main() -> None:
    workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
    config = uvicorn.Config("gmpe_service.app:app", host=os.environ.get("GMPE_HOST", "::"),
                            port=int(os.environ.get("PORT", "8080")), workers=workers)
    if workers > 1:
        uvicorn.run("gmpe_service.app:app", host=config.host, port=config.port, workers=workers)
        return
    uvicorn.Server(config).run(sockets=[_bind(config.host, config.port)])


def _bind(host: str, port: int) -> socket.socket:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if family == socket.AF_INET6:
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    sock.bind((host, port))
    sock.set_inheritable(True)
    return sock


if __name__ == "__main__":
    main()
