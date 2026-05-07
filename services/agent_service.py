from livekit.agents import JobContext
from livekit.agents.llm import ChatContext
from livekit.agents.voice import Agent
from livekit.plugins import openai, deepgram, silero

from core.config import logger, groq_pool, deepgram_pool
from core.database import get_interview_context

async def entrypoint(ctx: JobContext):
    logger.info(f"🚀 [AGENT DISPATCHED] Job received for room: {ctx.room.name}")
    
    try:
        # 1. Connect to the LiveKit Room immediately
        logger.info("🔌 [AGENT] Connecting to LiveKit room...")
        await ctx.connect()
        logger.info(f"✅ [AGENT] Connected to LiveKit room: {ctx.room.name}")

        # 2. Fetch Context
        interview = get_interview_context(ctx.room.name)
        candidate = interview.get("candidate_name", "Candidate") if interview else "Candidate"
        role = interview.get("role", "Software Engineer") if interview else "Software Engineer"
        company = interview.get("company", "Tech Company") if interview else "Tech Company"
        jd = interview.get("job_description", "") if interview else ""
        exp = interview.get("experience_level", "Mid-Level") if interview else "Mid-Level"
        round_type = interview.get("round_type", "Technical") if interview else "Technical"
        behavior = interview.get("agent_behavior", "Professional") if interview else "Professional"
        voice_id = interview.get("voice_id", "aura-asteria-en") if interview else "aura-asteria-en"

        logger.info(f"🧠 [AGENT] Profile configured: {behavior} interviewer for {role} at {company}")

        system_prompt = f"""
        You are an expert Interviewer at {company}.
        You are conducting a {round_type} mock interview for the role of {role} (Experience: {exp}).
        Your personality is: {behavior}.
        Keep your responses concise and conversational (1-3 sentences maximum).
        Job Description context: {jd}
        """

        chat_ctx = ChatContext()
        chat_ctx.add_message(role="system", content=system_prompt)
        
        # 3. Initialize Models
        logger.info("⚙️ [AGENT] Initializing STT, LLM, and TTS pipelines...")
        current_dg_key = next(deepgram_pool)
        current_groq_key = next(groq_pool)
        
        stt = deepgram.STT(api_key=current_dg_key)
        tts = deepgram.TTS(api_key=current_dg_key, model=voice_id)
        llm = openai.LLM(
            base_url="https://api.groq.com/openai/v1",
            api_key=current_groq_key,
            model="llama-3.3-70b-versatile"
        )

        assistant = Agent(
            instructions=system_prompt,
            chat_ctx=chat_ctx,
            vad=silero.VAD.load(),
            stt=stt,
            llm=llm,
            tts=tts,
            allow_interruptions=True,
        )

        # 4. Wait for user
        logger.info("⏳ [AGENT] Waiting for candidate to join audio track...")
        participant = None
        for p in ctx.room.participants.values():
            if not p.is_local:
                participant = p
                break
                
        if not participant:
            participant = await ctx.wait_for_participant()
            
        logger.info(f"🎙️ [AGENT] Candidate '{participant.identity}' joined! Starting interview.")
        
        initial_greeting = f"Hi {candidate}, I'm your technical interviewer today. Thanks for joining the session for the {role} position. To start, could you tell me a little bit about your background?"
        await assistant.say(initial_greeting, allow_interruptions=True)
        
        async with assistant.run(ctx.room, participant) as session:
            logger.info("💬 [AGENT] Conversation session is active and running.")
            await session.wait_for_done()
            logger.info("🏁 [AGENT] Interview session completed gracefully.")

    except Exception as e:
        logger.error(f"❌ [AGENT] FATAL ERROR during session: {str(e)}", exc_info=True)