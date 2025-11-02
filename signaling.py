from fastapi import WebSocket

class SignalingServer:
    def __init__(self):
        self.active_connections = {}

    async def connect(self, websocket: WebSocket, username: str):
        await websocket.accept()
        self.active_connections[username] = websocket
        await self.broadcast("Server", f"{username} joined")

    async def disconnect(self, username: str):
        self.active_connections.pop(username, None)
        await self.broadcast("Server", f"{username} left")

    async def broadcast(self, sender: str, message: str):
        for user, ws in self.active_connections.items():
            await ws.send_text(f"{sender}: {message}")
