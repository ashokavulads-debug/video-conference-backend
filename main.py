# main.py
import asyncio, json, os, uuid, logging
from typing import Dict
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from contextlib import asynccontextmanager
from aiortc import RTCPeerConnection, RTCSessionDescription
from aiortc.contrib.media import MediaRecorder
from datetime import datetime, timedelta
from jose import jwt

# --- Config ---
SECRET_KEY = "mysecretkey"
ALGORITHM = "HS256"
RECORDINGS_DIR = "recordings"
os.makedirs(RECORDINGS_DIR, exist_ok=True)

logging.basicConfig(level=logging.INFO)
pcs = set()
connections: Dict[str, WebSocket] = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("Starting FastAPI WebRTC backend...")
    yield
    logging.info("Shutting down - closing peer connections...")
    coros = [pc.close() for pc in pcs]
    await asyncio.gather(*coros)
    pcs.clear()
    logging.info("Shutdown complete.")

app = FastAPI(lifespan=lifespan, title="Video Conference Backend")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def create_access_token(data: dict, expires_minutes: int = 60):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=expires_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

async def broadcast_json(payload: dict, exclude: str = None):
    text = json.dumps(payload)
    for user, ws in list(connections.items()):
        if user == exclude: continue
        try:
            await ws.send_text(text)
        except:
            try: await ws.close()
            except: pass
            connections.pop(user, None)

@app.get("/")
async def root():
    return {"message": "✅ FastAPI Video Conference Backend running"}

@app.websocket("/ws/{username}")
async def websocket_endpoint(websocket: WebSocket, username: str):
    await websocket.accept()
    connections[username] = websocket
    logging.info(f"[+] WS connected: {username} ({len(connections)})")
    await broadcast_json({"type":"join","name":username}, exclude=username)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            mtype = msg.get("type")
            if mtype == "chat":
                await broadcast_json({"type":"chat","from":username,"msg":msg.get("msg")}, exclude=None)
            elif mtype == "signal":
                # direct signaling
                target = msg.get("to")
                if target and target in connections:
                    await connections[target].send_text(json.dumps({"type":"signal","from":username,"data": msg.get("data")}))
            elif mtype == "upload_notify":
                await broadcast_json({"type":"file","from":username,"filename": msg.get("filename"), "url": msg.get("url")}, exclude=None)
            elif mtype == "reaction":
                await broadcast_json({"type":"reaction","from":username,"emoji": msg.get("emoji")}, exclude=None)
            else:
                await broadcast_json({"type":"unknown","from":username,"data": msg}, exclude=None)
    except WebSocketDisconnect:
        logging.info(f"[-] WS disconnected: {username}")
        connections.pop(username, None)
        await broadcast_json({"type":"left","name":username}, exclude=None)
    except Exception as e:
        logging.exception("WS error")
        connections.pop(username, None)
        try: await websocket.close()
        except: pass

@app.post("/offer")
async def offer(request: Request):
    params = await request.json()
    sdp = params.get("sdp"); stype = params.get("type","offer")
    if not sdp:
        return JSONResponse({"error":"missing sdp"}, status_code=400)
    offer = RTCSessionDescription(sdp=sdp, type=stype)
    pc = RTCPeerConnection()
    pcs.add(pc)
    logging.info(f"[*] Created RTCPeerConnection (total {len(pcs)})")
    filename = os.path.join(RECORDINGS_DIR, f"rcv_{uuid.uuid4().hex}.mp4")
    recorder = MediaRecorder(filename)
    @pc.on("track")
    async def on_track(track):
        logging.info(f"📡 Received track: kind={track.kind}")
        await recorder.start()
        recorder.addTrack(track)
        @track.on("ended")
        async def on_ended():
            logging.info(f"🛑 Track ended: {track.kind}")
            await recorder.stop()
            await broadcast_json({"type":"recording_saved","file": os.path.basename(filename)})
    await pc.setRemoteDescription(offer)
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)
    logging.info("[+] Returning SDP answer")
    return JSONResponse({"sdp": pc.localDescription.sdp, "type": pc.localDescription.type})

@app.post("/upload")
async def upload_file(file: UploadFile = File(...), username: str = Form(...)):
    filename = f"{username}_{int(datetime.utcnow().timestamp())}_{file.filename}"
    dest = os.path.join(RECORDINGS_DIR, filename)
    contents = await file.read()
    with open(dest, "wb") as f: f.write(contents)
    url = f"/files/{filename}"
    await broadcast_json({"type":"file","from": username, "filename": filename, "url": url})
    return {"ok": True, "filename": filename, "url": url}

@app.get("/files/{fname}")
async def get_file(fname: str):
    path = os.path.join(RECORDINGS_DIR, fname)
    if not os.path.exists(path):
        return JSONResponse({"error":"not found"}, status_code=404)
    return FileResponse(path, media_type="application/octet-stream", filename=fname)

@app.get("/whoami")
async def whoami():
    return {"connected_users": list(connections.keys())}

# Run locally: uvicorn main:app --host 0.0.0.0 --port 10000
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=10000, reload=False)
