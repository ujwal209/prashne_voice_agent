import os
import logging
import sys
import threading
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("prashne-voice")

logging.getLogger("livekit").setLevel(logging.WARNING)
logging.getLogger("livekit.agents").setLevel(logging.WARNING)

# ==========================================
# SMART API KEY MANAGER
# ==========================================
class APIKeyManager:
    def __init__(self, env_var_name: str):
        self.lock = threading.Lock()
        self.keys = []
        self.current_index = 0
        
        # Pull the keys from the .env file (supports comma-separated)
        raw_keys = os.getenv(env_var_name, "")
        self.keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
        
        # Fallback if they used a singular key name by accident
        if not self.keys:
            singular_fallback = os.getenv(env_var_name.replace("KEYS", "KEY"))
            if singular_fallback:
                self.keys = [singular_fallback.strip()]

        if not self.keys:
            logger.error(f"🚨 CRITICAL: No API keys found for {env_var_name}!")

    def get_next_key(self) -> str:
        """Thread-safe round-robin key dispenser"""
        with self.lock:
            if not self.keys:
                return ""
            
            key = self.keys[self.current_index]
            # Move to the next key for the next interview
            self.current_index = (self.current_index + 1) % len(self.keys)
            return key

# Initialize your pools
groq_manager = APIKeyManager("GROQ_API_KEYS")
deepgram_manager = APIKeyManager("DEEPGRAM_API_KEYS")

LIVEKIT_URL = os.getenv("LIVEKIT_URL")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET")
MONGO_URL = os.getenv("MONGODB_URL")
DB_NAME = os.getenv("DATABASE_NAME", "prashne_monolith")