from fastapi import APIRouter, HTTPException
from livekit import api
from core.config import logger, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, LIVEKIT_URL
from models.api_models import TokenRequest

router = APIRouter()

@router.get("/")
@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Prashne Voice Node", "version": "2.0.0"}

@router.post("/token")
async def generate_token(request: TokenRequest):
    logger.info(f"🔑 Generating token requested for room: {request.room_name} | User: {request.identity}")
    
    try:
        if not LIVEKIT_API_KEY or not LIVEKIT_API_SECRET:
            logger.error("❌ LiveKit credentials missing!")
            raise HTTPException(status_code=500, detail="Server misconfiguration: Missing LiveKit keys.")

        token = api.AccessToken(LIVEKIT_API_KEY, LIVEKIT_API_SECRET) \
            .with_identity(request.identity) \
            .with_name(request.name or request.identity) \
            .with_grants(api.VideoGrants(
                room_join=True,
                room=request.room_name,
            ))

        jwt_token = token.to_jwt()
        logger.info(f"✅ Token successfully generated for {request.identity}")
        
        return {
            "token": jwt_token,
            "url": LIVEKIT_URL
        }
    except Exception as e:
        logger.error(f"❌ Token generation failed: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Token generation failed: {str(e)}")