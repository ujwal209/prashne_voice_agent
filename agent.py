import asyncio
import os
import logging
import sys
import threading
from dotenv import load_dotenv
from pymongo import MongoClient

from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    cli,
)
from livekit.plugins import openai, deepgram, silero

load_dotenv()

# ==========================================
# 1. LOGGING SETUP
# ==========================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("prashne-worker")

# ==========================================
# 2. SMART API KEY MANAGER
# ==========================================
class APIKeyManager:
    def __init__(self, env_var_name: str):
        self.lock = threading.Lock()
        self.keys = []
        self.current_index = 0
        
        raw_keys = os.getenv(env_var_name, "")
        self.keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
        
        if not self.keys:
            singular_fallback = os.getenv(env_var_name.replace("KEYS", "KEY"))
            if singular_fallback:
                self.keys = [singular_fallback.strip()]

        if not self.keys:
            logger.error(f"🚨 CRITICAL: No API keys found for {env_var_name}!")

    def get_next_key(self) -> str:
        with self.lock:
            if not self.keys:
                return ""
            key = self.keys[self.current_index]
            self.current_index = (self.current_index + 1) % len(self.keys)
            return key

groq_manager = APIKeyManager("GROQ_API_KEYS")
deepgram_manager = APIKeyManager("DEEPGRAM_API_KEYS")

# ==========================================
# 3. MONGODB CONTEXT FETCHER
# ==========================================
def get_interview_context(room_name: str):
    try:
        mongo_url = os.getenv("MONGODB_URL")
        if not mongo_url:
            return None
            
        client = MongoClient(mongo_url, serverSelectionTimeoutMS=5000)
        db = client[os.getenv("DATABASE_NAME", "prashne_monolith")]
        return db.interviews.find_one({"room_name": room_name})
    except Exception as e:
        logger.error(f"❌ DB fetch failed for {room_name}: {e}")
        return None

# ==========================================
# 4. THE NEW AGENT SERVER
# ==========================================
server = AgentServer()

@server.rtc_session()
async def entrypoint(ctx: JobContext):
    logger.info(f"🚀 Booting Agent Session for room: {ctx.room.name}")
    
    try:
        await ctx.connect()
        logger.info(f"✅ Connected to LiveKit room: {ctx.room.name}")

        interview = get_interview_context(ctx.room.name)
        candidate = interview.get("candidate_name", "Candidate") if interview else "Candidate"
        role = interview.get("role", "Software Engineer") if interview else "Software Engineer"
        company = interview.get("company", "Tech Company") if interview else "Tech Company"
        jd = interview.get("job_description", "") if interview else ""
        exp = interview.get("experience_level", "Mid-Level") if interview else "Mid-Level"
        round_type = interview.get("round_type", "Technical") if interview else "Technical"
        behavior = interview.get("agent_behavior", "Professional") if interview else "Professional"

        system_prompt = f"""
        You are an expert Interviewer at {company}.
        You are conducting a {round_type} mock interview for the role of {role} (Experience: {exp}).
        Your personality is: {behavior}.
        Keep your responses concise and conversational (1-3 sentences maximum).
        Job Description context: {jd}
        """
        
        current_dg_key = deepgram_manager.get_next_key()
        current_groq_key = groq_manager.get_next_key()
        
        logger.info("⚙️ Initializing Modern Pipeline...")
        
        stt = deepgram.STT(api_key=current_dg_key)
        tts = deepgram.TTS(api_key=current_dg_key, model="aura-asteria-en")
        llm = openai.LLM(
            base_url="https://api.groq.com/openai/v1",
            api_key=current_groq_key,
            model="llama-3.3-70b-versatile"
        )

        # 🚨 THE FIX: AgentSession only takes the hardware/models now!
        session = AgentSession(
            vad=silero.VAD.load(),
            stt=stt,
            llm=llm,
            tts=tts,
        )

        # 🚨 THE FIX: The Agent handles the system prompt directly via instructions!
        agent = Agent(
            instructions=system_prompt
        )

        logger.info("⏳ Waiting for candidate to join audio track...")
        participant = await ctx.wait_for_participant()
        logger.info(f"🎙️ Candidate '{participant.identity}' joined. Starting session.")

        await session.start(agent=agent, room=ctx.room)
        
        initial_greeting = f"Hi {candidate}, I'm your technical interviewer today. Thanks for joining the session for the {role} position. To start, could you tell me a little bit about your background?"
        await session.generate_reply(instructions=initial_greeting)

    except asyncio.CancelledError:
        logger.info("🛑 Session cancelled.")
    except Exception as e:
        logger.error(f"❌ FATAL ERROR during session: {str(e)}", exc_info=True)

# ==========================================
# 5. NEW CLI RUNNER
# ==========================================
if __name__ == "__main__":
    logger.info("🟢 Prashne Background Worker initializing...")
    cli.run_app(server)