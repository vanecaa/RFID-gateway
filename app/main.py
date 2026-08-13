# app/main.py
from fastapi import FastAPI, HTTPException
import threading, socket, datetime as dt
from contextlib import asynccontextmanager
import threading
import logging

log = logging.getLogger("sevice-error")
logging.basicConfig(level=logging.INFO)


TCP_HOST, TCP_PORT = "0.0.0.0", 9001   # слушаем порт от считывателя
HTTP_HOST, HTTP_PORT = "0.0.0.0", 8000 # для 1С порт http
BUFFER_SIZE = 1_000                  


events = []
lock = threading.Lock()


def parse_frame(frame: bytes):
    # проверка длины пакета и заголовка
    if len(frame) < 55 or frame[0] != 0x02 or frame[4] != 0x22:
        raise ValueError("пакет слишком короткий или нет STX (0x02)")

    # извлечение длины пакета
    total_len = int.from_bytes(frame[1:3], "big")
    if len(frame) < total_len:
        raise ValueError(f"ожидал {total_len} байт, пришло {len(frame)}")
    frame = frame[:total_len]

    # извлечение полей
    tid_b, time_b, date_b, antenna = frame[31:43], frame[43:47], frame[47:51], frame[52]

    # проверка размеров полей
    if len(tid_b) != 12 or len(time_b) != 4 or len(date_b) != 4:
        raise ValueError("неожиданные размеры полей")

   
    tid_hex = tid_b.hex().upper()
    tid_dec = int.from_bytes(tid_b[-3:], "big")


    HH, MM = time_b[0], time_b[1]
    ms = int.from_bytes(time_b[2:4], "big")
    SS, msec = ms // 1000, ms % 1000


    century = date_b[0]
    year2   = date_b[1]
    month   = date_b[2]
    day     = date_b[3]
    year    = century * 100 + year2


    ts = dt.datetime(year, month, day, HH, MM, SS, msec * 1000, tzinfo=dt.timezone.utc).isoformat()

    # возврат результата
    return {
        "tid_hex": tid_hex,
        "tid_dec": tid_dec,
        "antenna": antenna,
        "dt": ts,
        "raw_hex": frame.hex().upper(),
    }
# TCP сервер

def handle_client(conn, addr):
    print(f"[TCP] Подключение от: {addr}")
    try:
        while True:
            data = conn.recv(1024)
            if not data:
                break
            try:
                evt = parse_frame(data)
                with lock:
                    if not events or events[-1]["tid_hex"] != evt["tid_hex"] or events[-1]["antenna"] != evt["antenna"]:
                        events.append(evt)
                        events[:] = events[-BUFFER_SIZE:]
                print("[OK]", evt)
            except Exception as e:
                print("[parse error]", e)
    except Exception as e:
        print("[connection error]", e)
    finally:
        try:
            conn.close()
        except:
            pass
        print(f"[TCP] Отключение от: {addr}")

def tcp_server():
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    
    try:
        server_socket.bind((TCP_HOST, TCP_PORT))
        server_socket.listen(5)
        print(f"[TCP] Сервер запущен на {TCP_HOST}:{TCP_PORT}")
        print("[TCP] Ожидание подключения...")
        
        while True:
            client_socket, client_address = server_socket.accept()
            print(f"[TCP] Подключение от: {client_address}")


            threading.Thread(target=handle_client, args=(client_socket, client_address), daemon=True).start()
    
    except KeyboardInterrupt:
        print("\n[TCP] Сервер остановлен")
    except Exception as e:
        print(f"[TCP] Ошибка сервера: {e}")
    finally:
        server_socket.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    tcp_thread = threading.Thread(target=tcp_server, daemon=True)
    tcp_thread.start()
    try:
        yield
    finally:
        log.info("[LIFESPAN] Application shutdown")

app = FastAPI(lifespan=lifespan)

@app.get("/api/v1/health")
def health():
    with lock:
        return {"status": "ok", "buffer": len(events)}

@app.get("/api/v1/rfid/last")
def last():
    with lock:
        if not events:
            raise HTTPException(status_code=404, detail="No events")
        return events[-1]

@app.get("/api/v1/rfid/snapshot")
def snapshot(limit: int = 100):
    with lock:
        
        return events[-max(1, min(limit, BUFFER_SIZE)):]

@app.post("/api/v1/rfid/clear")
def clear():
    with lock:
        events.clear()
    return {"ok": True, "buffer": 0}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=HTTP_HOST, port=HTTP_PORT, reload=False)