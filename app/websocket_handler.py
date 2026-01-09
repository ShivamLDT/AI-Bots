"""WebSocket Connection Manager"""
import json
import asyncio
from typing import Dict, Optional
from fastapi import WebSocket, WebSocketDisconnect
from loguru import logger
from datetime import datetime


class ConnectionManager:
    """Manages WebSocket connections for voice bot sessions"""
    
    def __init__(self):
        # Store active connections: {session_id: websocket}
        self.active_connections: Dict[str, WebSocket] = {}
        # Store connection metadata
        self.connection_metadata: Dict[str, Dict] = {}
        # Heartbeat tasks
        self.heartbeat_tasks: Dict[str, asyncio.Task] = {}
    
    async def connect(self, websocket: WebSocket, session_id: str, bot_type: str):
        """
        Accept and register a new WebSocket connection
        
        Args:
            websocket: FastAPI WebSocket instance
            session_id: Unique session identifier
            bot_type: Type of bot (lead_qualifier or loan_eligibility)
        """
        await websocket.accept()
        self.active_connections[session_id] = websocket
        self.connection_metadata[session_id] = {
            "bot_type": bot_type,
            "connected_at": datetime.utcnow(),
            "last_activity": datetime.utcnow(),
            "message_count": 0
        }
        
        # Start heartbeat task
        self.heartbeat_tasks[session_id] = asyncio.create_task(
            self._heartbeat(session_id)
        )
        
        logger.info(f"[{session_id}] WebSocket connected | Bot: {bot_type}")
        
        # Send welcome message
        await self.send_message(session_id, {
            "type": "connection",
            "status": "connected",
            "session_id": session_id,
            "bot_type": bot_type,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        logger.debug(
            f"[{session_id}] Connection established | "
            f"Active connections: {len(self.active_connections)}"
        )
    
    async def disconnect(self, session_id: str):
        """
        Disconnect and cleanup a WebSocket connection
        
        Args:
            session_id: Session to disconnect
        """
        if session_id in self.active_connections:
            # Cancel heartbeat task
            if session_id in self.heartbeat_tasks:
                self.heartbeat_tasks[session_id].cancel()
                del self.heartbeat_tasks[session_id]
            
            # Remove connection
            del self.active_connections[session_id]
            
            if session_id in self.connection_metadata:
                metadata = self.connection_metadata[session_id]
                duration = (datetime.utcnow() - metadata["connected_at"]).total_seconds()
                logger.debug(
                    f"[{session_id}] Connection stats: "
                    f"Duration: {duration:.1f}s | "
                    f"Messages: {metadata['message_count']}"
                )
                del self.connection_metadata[session_id]
            
            logger.info(f"[{session_id}] WebSocket disconnected | Active: {len(self.active_connections)}")
    
    async def send_message(self, session_id: str, message: Dict):
        """
        Send a message to a specific session
        
        Args:
            session_id: Target session
            message: Message dict to send (will be JSON encoded)
        """
        if session_id not in self.active_connections:
            logger.warning(f"Attempted to send message to disconnected session: {session_id}")
            return
        
        try:
            websocket = self.active_connections[session_id]
            await websocket.send_json(message)
            
            # Update metadata
            if session_id in self.connection_metadata:
                self.connection_metadata[session_id]["last_activity"] = datetime.utcnow()
                self.connection_metadata[session_id]["message_count"] += 1
            
        except Exception as e:
            logger.error(f"Error sending message to {session_id}: {e}")
            await self.disconnect(session_id)
    
    async def send_text(self, session_id: str, text: str):
        """
        Send a plain text message to a session
        
        Args:
            session_id: Target session
            text: Text message to send
        """
        await self.send_message(session_id, {
            "type": "message",
            "role": "assistant",
            "content": text,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    async def broadcast(self, message: Dict):
        """
        Broadcast a message to all active connections
        
        Args:
            message: Message to broadcast
        """
        disconnected = []
        
        for session_id, websocket in self.active_connections.items():
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Error broadcasting to {session_id}: {e}")
                disconnected.append(session_id)
        
        # Cleanup disconnected sessions
        for session_id in disconnected:
            await self.disconnect(session_id)
    
    async def receive_message(self, websocket: WebSocket, session_id: str) -> Optional[Dict]:
        """
        Receive and parse a message from WebSocket
        
        Args:
            websocket: WebSocket instance
            session_id: Session identifier
        
        Returns:
            Parsed message dict or None if error
        """
        try:
            # Try to receive JSON
            try:
                data = await websocket.receive_json()
            except json.JSONDecodeError:
                # Fallback to text
                text = await websocket.receive_text()
                data = {"type": "message", "content": text}
            
            # Update last activity
            if session_id in self.connection_metadata:
                self.connection_metadata[session_id]["last_activity"] = datetime.utcnow()
            
            return data
            
        except WebSocketDisconnect:
            logger.info(f"WebSocket disconnected by client: {session_id}")
            await self.disconnect(session_id)
            return None
        except Exception as e:
            logger.error(f"Error receiving message from {session_id}: {e}")
            return None
    
    async def _heartbeat(self, session_id: str):
        """
        Send periodic heartbeat messages to keep connection alive
        
        Args:
            session_id: Session to send heartbeat to
        """
        try:
            while session_id in self.active_connections:
                await asyncio.sleep(30)  # Send heartbeat every 30 seconds
                
                if session_id in self.active_connections:
                    await self.send_message(session_id, {
                        "type": "heartbeat",
                        "timestamp": datetime.utcnow().isoformat()
                    })
        except asyncio.CancelledError:
            logger.debug(f"Heartbeat task cancelled for {session_id}")
        except Exception as e:
            logger.error(f"Heartbeat error for {session_id}: {e}")
    
    def is_connected(self, session_id: str) -> bool:
        """Check if a session is connected"""
        return session_id in self.active_connections
    
    def get_connection_info(self, session_id: str) -> Optional[Dict]:
        """Get metadata about a connection"""
        return self.connection_metadata.get(session_id)
    
    def get_active_sessions(self) -> list:
        """Get list of all active session IDs"""
        return list(self.active_connections.keys())
    
    def get_stats(self) -> Dict:
        """Get statistics about all connections"""
        return {
            "total_active": len(self.active_connections),
            "sessions": [
                {
                    "session_id": sid,
                    "bot_type": meta["bot_type"],
                    "connected_at": meta["connected_at"].isoformat(),
                    "message_count": meta["message_count"]
                }
                for sid, meta in self.connection_metadata.items()
            ]
        }


# Global connection manager instance
connection_manager = ConnectionManager()

