import socket

import pytest


class NetworkBlocked(RuntimeError):
    pass


def _refuse(*args: object, **kwargs: object) -> socket.socket:
    raise NetworkBlocked("tests must not open network sockets")


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "socket", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
