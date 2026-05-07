from pymongo import MongoClient
from core.config import logger, MONGO_URL, DB_NAME

def get_interview_context(room_name: str):
    logger.info(f"🔍 Fetching interview context from DB for room: {room_name}")
    try:
        if not MONGO_URL:
            logger.warning("⚠️ MONGODB_URL not set. Using fallback context.")
            return None
            
        client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)
        db = client[DB_NAME]
        interview = db.interviews.find_one({"room_name": room_name})
        
        if interview:
            logger.info("✅ Successfully loaded interview context from DB.")
        else:
            logger.warning(f"⚠️ No interview found in DB for room {room_name}.")
            
        return interview
    except Exception as e:
        logger.error(f"❌ Database connection failed: {str(e)}")
        return None