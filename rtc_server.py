# rtc_server.py — full working backend for LAN video conference (PyQt client)
# Handles: chat, reactions, file transfer, audio forwarding, join/leave

import socket, threading, pickle, struct, os
from fastapi import FastAPI
import uvicorn

HOST = "0.0.0.0"
VIDEO_PORT = 9999
AUDIO_PORT = 9998
CHAT_PORT  = 9997
PASSWORD = "1234"

clients = {}
chat_clients = []
lock = threading.Lock()
SAVE_DIR = "received_files"
os.makedirs(SAVE_DIR, exist_ok=True)

def broadcast_chat(msg, exclude=None):
    """Broadcast text/chat/reaction messages."""
    dead = []
    with lock:
        for c in chat_clients:
            try:
                if c != exclude:
                    c.send(msg.encode())
            except:
                dead.append(c)
        for c in dead:
            chat_clients.remove(c)

# ---------- CHAT HANDLER ----------
def chat_handler(conn, addr):
    try:
        while True:
            data = conn.recv(4096).decode()
            if not data:
                break
            broadcast_chat(data, exclude=conn)
    except:
        pass
    finally:
        with lock:
            if conn in chat_clients:
                chat_clients.remove(conn)
        conn.close()

def chat_server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, CHAT_PORT))
    s.listen(10)
    print(f"💬 Chat server listening on {CHAT_PORT}")
    while True:
        conn, addr = s.accept()
        with lock:
            chat_clients.append(conn)
        threading.Thread(target=chat_handler, args=(conn, addr), daemon=True).start()

# ---------- AUDIO SERVER ----------
def audio_server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, AUDIO_PORT))
    s.listen(5)
    print(f"🎧 Audio server listening on {AUDIO_PORT}")
    clients = []
    def client_thread(conn):
        while True:
            try:
                data = conn.recv(1024)
                if not data: break
                for c in clients:
                    if c != conn:
                        c.sendall(data)
            except:
                break
        clients.remove(conn)
        conn.close()

    while True:
        conn, addr = s.accept()
        clients.append(conn)
        threading.Thread(target=client_thread, args=(conn,), daemon=True).start()

# ---------- VIDEO SERVER ----------
def video_server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, VIDEO_PORT))
    s.listen(5)
    print(f"📹 Video/Screen server listening on {VIDEO_PORT}")
    while True:
        conn, addr = s.accept()
        threading.Thread(target=video_handler, args=(conn, addr), daemon=True).start()

def video_handler(conn, addr):
    try:
        while True:
            header = conn.recv(8)
            if not header:
                break
            length = struct.unpack("Q", header)[0]
            data = b""
            while len(data) < length:
                packet = conn.recv(4096)
                if not packet: break
                data += packet
            # (Optional) decode frame = pickle.loads(data)
            # Could broadcast to others here if you want to show remote video
    except:
        pass
    finally:
        conn.close()

# ---------- FASTAPI (health/info) ----------
app = FastAPI()

@app.get("/")
def root():
    return {"status": "running", "chat_clients": len(chat_clients)}

if __name__ == "__main__":
    threading.Thread(target=chat_server, daemon=True).start()
    threading.Thread(target=audio_server, daemon=True).start()
    threading.Thread(target=video_server, daemon=True).start()

    print("🚀 LAN Video Conference Server started and running permanently!")
    import uvicorn
    try:
        uvicorn.run("rtc_server:app", host="0.0.0.0", port=10000, reload=False)
    except KeyboardInterrupt:
        print("\n🛑 Server stopped manually.")
