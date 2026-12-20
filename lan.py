import json
import socket
import threading

PORT = 40123


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class Connection:
    """TCP-сокет + отправка JSON-строк с разделителем \\n."""
    def __init__(self, sock):
        self.sock = sock
        self._lock = threading.Lock()
        self._closed = False

    def send(self, obj):
        if self._closed:
            return
        try:
            data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
            with self._lock:
                self.sock.sendall(data)
        except Exception:
            self._closed = True

    def close(self):
        self._closed = True
        try:
            self.sock.close()
        except Exception:
            pass


class HostServer:
    """Ждёт одного клиента (кооп на двоих)."""
    def __init__(self, port=PORT):
        self.port = port
        self.conn = None
        self.connected = threading.Event()
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind(("0.0.0.0", port))
        self._server.listen(1)
        threading.Thread(target=self._accept_loop, daemon=True).start()

    def _accept_loop(self):
        try:
            sock, _ = self._server.accept()
            self.conn = Connection(sock)
            self.connected.set()
        except Exception:
            pass

    def stop(self):
        if self.conn is not None:
            self.conn.close()
        try:
            self._server.close()
        except Exception:
            pass


class Client:
    def __init__(self, host, port=PORT):
        sock = socket.create_connection((host, port), timeout=5)
        sock.settimeout(None)
        self.conn = Connection(sock)


def listen_messages(conn, on_message):
    """Поток чтения: on_message(dict). Молча умирает при разрыве."""
    def _run():
        try:
            f = conn.sock.makefile("r", encoding="utf-8")
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                on_message(obj)
        except Exception:
            pass
        finally:
            conn._closed = True
    threading.Thread(target=_run, daemon=True).start()