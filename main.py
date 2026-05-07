import os
import base64
import json
import traceback
from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import httpx
import uvicorn
from pymongo import MongoClient

load_dotenv()

app = FastAPI(title="Prashne Lightweight Voice API")

# Fix 1: Add CORS so the browser doesn't block the connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

def get_interview_context(room_name: str):
    try:
        client = MongoClient(os.getenv("MONGODB_URL"), serverSelectionTimeoutMS=5000)
        db = client[os.getenv("DATABASE_NAME", "prashne_monolith")]
        return db.interviews.find_one({"room_name": room_name})
    except Exception as e:
        print(f"DB Error: {e}")
        return None

async def transcribe_audio(audio_bytes: bytes) -> str:
    if not GROQ_API_KEY: return ""
    files = {"file": ("audio.webm", audio_bytes, "audio/webm")}
    data = {"model": "whisper-large-v3-turbo"}
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}
    
    async with httpx.AsyncClient() as client:
        res = await client.post("https://api.groq.com/openai/v1/audio/transcriptions", files=files, data=data, headers=headers, timeout=15.0)
        return res.json().get("text", "")

async def get_llm_response(messages: list) -> str:
    if not GROQ_API_KEY: return "Error: Missing Groq API Key."
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    payload = {"model": "llama-3.3-70b-versatile", "messages": messages, "temperature": 0.5, "max_tokens": 150}
    
    async with httpx.AsyncClient() as client:
        res = await client.post("https://api.groq.com/openai/v1/chat/completions", json=payload, headers=headers, timeout=15.0)
        return res.json()["choices"][0]["message"]["content"]

async def generate_speech(text: str, voice_id: str = "aura-asteria-en") -> bytes:
    if not DEEPGRAM_API_KEY: return b""
    headers = {"Authorization": f"Token {DEEPGRAM_API_KEY}", "Content-Type": "application/json"}
    payload = {"text": text}
    url = f"https://api.deepgram.com/v1/speak?model={voice_id}&encoding=linear16&sample_rate=24000"
    
    async with httpx.AsyncClient() as client:
        res = await client.post(url, json=payload, headers=headers, timeout=15.0)
        return res.content

@app.websocket("/ws/interview/{room_name}")
async def interview_websocket(websocket: WebSocket, room_name: str):
    # Fix 2: Accept immediately before doing ANY database work to prevent 400 Bad Request
    await websocket.accept()
    print(f"🟢 Client connected to room: {room_name}")
    
    try:
        interview = get_interview_context(room_name)
        company = interview.get("company", "Tech Company") if interview else "Tech Company"
        role = interview.get("role", "Software Engineer") if interview else "Software Engineer"
        candidate = interview.get("candidate_name", "Candidate") if interview else "Candidate"
        
        system_prompt = f"""You are an expert interviewer at {company} interviewing {candidate} for a {role} role. 
        Keep responses conversational, concise (1-2 sentences), and ask deep technical questions. Do not use asterisks or formatting."""
        
        chat_history = [{"role": "system", "content": system_prompt}]
        
        greeting = f"Hi {candidate}, thanks for joining. I'm ready when you are. Could you start by briefly introducing yourself?"
        chat_history.append({"role": "assistant", "content": greeting})
        
        audio_bytes = await generate_speech(greeting)
        if audio_bytes:
            await websocket.send_json({
                "type": "audio",
                "text": greeting,
                "audio_base64": base64.b64encode(audio_bytes).decode("utf-8")
            })

        while True:
            data = await websocket.receive_json()
            
            if data["type"] == "user_audio":
                audio_data = base64.b64decode(data["audio_base64"])
                
                user_text = await transcribe_audio(audio_data)
                if len(user_text.strip()) < 2:
                    continue 
                
                print(f"🗣️ User: {user_text}")
                chat_history.append({"role": "user", "content": user_text})
                
                ai_text = await get_llm_response(chat_history)
                print(f"🧠 AI: {ai_text}")
                chat_history.append({"role": "assistant", "content": ai_text})
                
                ai_audio = await generate_speech(ai_text)
                
                await websocket.send_json({
                    "type": "audio",
                    "text": ai_text,
                    "audio_base64": base64.b64encode(ai_audio).decode("utf-8")
                })
                
    except WebSocketDisconnect:
        print(f"🔴 Client disconnected from {room_name}")
    except Exception as e:
        print(f"❌ Socket Error: {e}")
        traceback.print_exc()

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)