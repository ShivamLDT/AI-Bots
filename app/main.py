"""FastAPI Application Entry Point"""
import uuid
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel
from twilio.twiml.voice_response import VoiceResponse, Gather
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from loguru import logger
import sys

from app.config import settings
from app.database import init_db, close_db, get_db
from app.models import (
    BotType, CallSession, ConversationTurn, LeadQualificationRecord,
    LoanApplicationRecord, CallSessionCreate,
    CallSessionResponse, PerformanceStats, CallStatus
)
from app.websocket_handler import connection_manager
from app.conversation_engine import ConversationEngine
from app.llm_service import llm_service
from app.telephony_service import telephony_service
from app.speech_service import speech_service

phone_call_sessions: dict = {}


logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    level=settings.log_level
)
logger.add(
    settings.log_file,
    rotation="10 MB",
    retention="7 days",
    level=settings.log_level
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Voice AI Bot application...")
    await init_db()
    logger.info("Application started successfully")
    yield
    logger.info("Shutting down application...")
    await close_db()
    logger.info("Application shut down complete")


app = FastAPI(
    title=settings.app_name,
    description="Voice AI Bot with WebSocket support for real-time conversations",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    with open("static/index.html", "r") as f:
        return f.read()


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "environment": settings.environment,
        "llm_model": settings.llm_model,
        "telephony_enabled": telephony_service.is_enabled(),
        "speech_enabled": True,
        "whisper_model": settings.whisper_model_size
    }


@app.post("/sessions", response_model=CallSessionResponse)
async def create_session(
    session_data: CallSessionCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new conversation session"""
    session_id = str(uuid.uuid4())
    
    db_session = CallSession(
        session_id=session_id,
        bot_type=session_data.bot_type.value,
        phone_number=session_data.phone_number,
        start_time=datetime.utcnow(),
        status=CallStatus.INITIATED.value
    )
    
    db.add(db_session)
    await db.commit()
    await db.refresh(db_session)
    
    logger.info(f"Created session: {session_id} for bot type: {session_data.bot_type.value}")
    
    return CallSessionResponse(
        session_id=session_id,
        bot_type=session_data.bot_type.value,
        status=CallStatus.INITIATED.value,
        start_time=db_session.start_time
    )


@app.get("/sessions/{session_id}")
async def get_session(session_id: str, db: AsyncSession = Depends(get_db)):
    """Get session details"""
    result = await db.execute(
        select(CallSession).where(CallSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    result = await db.execute(
        select(ConversationTurn)
        .where(ConversationTurn.session_id == session_id)
        .order_by(ConversationTurn.timestamp)
    )
    turns = result.scalars().all()
    
    return {
        "session_id": session.session_id,
        "bot_type": session.bot_type,
        "status": session.status,
        "start_time": session.start_time.isoformat(),
        "end_time": session.end_time.isoformat() if session.end_time else None,
        "conversation": [
            {
                "role": turn.role,
                "message": turn.message,
                "timestamp": turn.timestamp.isoformat()
            }
            for turn in turns
        ]
    }


@app.get("/sessions/{session_id}/stats")
async def get_session_stats(session_id: str, db: AsyncSession = Depends(get_db)):
    """Get performance statistics for a session"""
    result = await db.execute(
        select(CallSession).where(CallSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Get conversation turns count (response times not stored in DB)
    result = await db.execute(
        select(ConversationTurn)
        .where(ConversationTurn.session_id == session_id)
    )
    turns = result.scalars().all()
    total_duration = session.total_duration_seconds if session else 0
    
    return PerformanceStats(
        session_id=session_id,
        avg_response_time_ms=0,  # Not stored in DB
        max_response_time_ms=0,   # Not stored in DB
        min_response_time_ms=0,   # Not stored in DB
        total_turns=len(turns),
        total_duration_seconds=total_duration,
        target_met=True  # Not tracked in DB
    )


@app.post("/api/speech/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Convert speech audio to text (STT)"""
    try:
        import asyncio
        
        audio_data = await asyncio.wait_for(file.read(), timeout=10.0)
        
        if len(audio_data) > 25 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Audio file too large (max 25MB)")
        
        if len(audio_data) == 0:
            raise HTTPException(status_code=400, detail="Empty audio file")
        
        mime_type = file.content_type or "audio/webm"
        transcript = await asyncio.wait_for(
            speech_service.transcribe_audio(audio_data, mime_type=mime_type),
            timeout=40.0
        )
        
        if not transcript or not transcript.strip():
            logger.warning("Empty transcript received")
            return {"text": ""}
        
        return {"text": transcript}
        
    except asyncio.TimeoutError:
        logger.error("Transcription endpoint timeout")
        raise HTTPException(status_code=504, detail="Transcription timeout - please try again")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error transcribing audio: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")


class SynthesizeRequest(BaseModel):
    text: str


@app.post("/api/speech/synthesize")
async def synthesize_speech(request: SynthesizeRequest):
    try:
        audio_data = await speech_service.generate_speech(request.text)
        return Response(
            content=audio_data,
            media_type="audio/wav",
            headers={"Content-Disposition": "attachment; filename=speech.wav"}
        )
    except Exception as e:
        logger.error(f"Error synthesizing speech: {e}")
        raise HTTPException(status_code=500, detail=str(e))



class InitiateCallRequest(BaseModel):
    to_number: str
    bot_type: str


@app.post("/api/calls/initiate")
async def initiate_phone_call(
    call_request: InitiateCallRequest,
    db: AsyncSession = Depends(get_db)
):
    """Initiate a phone call using Twilio"""
    if not telephony_service.is_enabled():
        raise HTTPException(
            status_code=400,
            detail="Twilio not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_PHONE_NUMBER in .env"
        )
    
    try:
        try:
            bot_type_enum = BotType(call_request.bot_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid bot_type: {call_request.bot_type}")
        
        session_id = str(uuid.uuid4())
        db_session = CallSession(
            session_id=session_id,
            bot_type=bot_type_enum.value,
            phone_number=call_request.to_number,
            start_time=datetime.utcnow(),
            status=CallStatus.INITIATED.value
        )
        db.add(db_session)
        await db.commit()
        
        webhook_base = settings.twilio_webhook_base_url.rstrip('/')
        webhook_url = f"{webhook_base}/twilio/voice/{bot_type_enum.value}/{session_id}"
        status_callback_url = f"{webhook_base}/twilio/status/{session_id}"
        
        logger.info(f"Initiating call to {call_request.to_number} for session {session_id}")
        logger.info(f"Webhook URL: {webhook_url}")
        
        call_sid = await telephony_service.initiate_call(
            to_number=call_request.to_number,
            bot_type=bot_type_enum.value,
            callback_url=webhook_url
        )
        
        if call_sid and session_id not in phone_call_sessions:
            phone_call_sessions[session_id] = {
                "call_sid": call_sid,
                "session_id": session_id,
                "bot_type": bot_type_enum.value,
                "phone_number": call_request.to_number,
                "status": "initiated"
            }
        
        if not call_sid:
            raise HTTPException(status_code=500, detail="Failed to initiate call via Twilio")
        
        
        logger.info(f"Call initiated successfully: {call_sid} → {session_id}")
        
        return {
            "call_sid": call_sid,
            "session_id": session_id,
            "to_number": call_request.to_number,
            "bot_type": bot_type_enum.value,
            "status": "initiated",
            "message": f"Call initiated to {call_request.to_number}"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error initiating call: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to initiate call: {str(e)}")


@app.post("/twilio/voice/{bot_type}/{session_id}")
async def twilio_voice_webhook(
    bot_type: str,
    session_id: str,
    db: AsyncSession = Depends(get_db),
    CallSid: str = Form(None),
    From: str = Form(None),
    CallStatus: str = Form(None),
    Digits: str = Form(None),
    SpeechResult: str = Form(None)
):
    """
    Twilio webhook endpoint - handles incoming call events and voice responses
    This endpoint is called by Twilio for:
    - Initial call (CallStatus='ringing' or 'in-progress')
    - User input (Digits from keypad or SpeechResult from voice)
    """
    try:
        call_sid = CallSid
        
        try:
            bot_type_enum = BotType(bot_type)
        except ValueError:
            logger.error(f"Invalid bot type in webhook: {bot_type}")
            response = VoiceResponse()
            response.say("Invalid bot configuration. Goodbye.", voice='alice')
            return Response(content=str(response), media_type="application/xml")
        
        result = await db.execute(
            select(CallSession).where(CallSession.session_id == session_id)
        )
        session = result.scalar_one_or_none()
        
        if not session:
            logger.error(f"Session not found: {session_id}")
            response = VoiceResponse()
            response.say("Session not found. Goodbye.", voice='alice')
            response.hangup()
            return Response(content=str(response), media_type="application/xml")
        
        is_first_call = (session_id not in phone_call_sessions) and not SpeechResult and not Digits
        
        logger.info(
            f"[{session_id}] Twilio webhook - CallSid: {CallSid}, "
            f"CallStatus: {CallStatus}, SpeechResult: {SpeechResult or 'None'}, "
            f"Digits: {Digits or 'None'}, is_first_call: {is_first_call}"
        )
        
        if is_first_call:
            conversation_engine = ConversationEngine(bot_type_enum, session_id)
            phone_call_sessions[session_id] = {
                "call_sid": call_sid,
                "conversation_engine": conversation_engine,
                "current_step": "greeting",
                "bot_type": bot_type
            }
            session.status = CallStatus.IN_PROGRESS.value
            await db.commit()
            
            greeting_response = await conversation_engine.start_conversation()
            greeting_message = greeting_response["message"]
            
            greeting_turn = ConversationTurn(
                session_id=session_id,
                role="assistant",
                message=greeting_message,
                timestamp=datetime.utcnow()
            )
            db.add(greeting_turn)
            await db.commit()
            
            response = VoiceResponse()
            response.say(greeting_message, voice='alice', language='en-US')
            
            gather = Gather(
                input='speech dtmf',
                language='en-US',
                speech_timeout='3',
                action=f'/twilio/voice/{bot_type}/{session_id}',
                method='POST',
                num_digits=1
            )
            response.append(gather)
            
            response.say("I didn't catch that. Please say yes or no, or press 1 for yes, 9 for no.", voice='alice', language='en-US')
            response.redirect(f'/twilio/voice/{bot_type}/{session_id}')
            
            logger.info(f"[{session_id}] Twilio webhook - Greeting sent via phone")
            return Response(content=str(response), media_type="application/xml")
        
        if session_id not in phone_call_sessions:
            logger.error(f"Session {session_id} not found in phone_call_sessions")
            response = VoiceResponse()
            response.say("Session error. Please call again. Goodbye.", voice='alice', language='en-US')
            response.hangup()
            return Response(content=str(response), media_type="application/xml")
        
        conversation_engine = phone_call_sessions[session_id]["conversation_engine"]
        response = VoiceResponse()
        
        user_input = None
        if SpeechResult:
            user_input = SpeechResult.strip()
            logger.info(f"[{session_id}] Received speech input: {user_input}")
        elif Digits:
            if Digits == '1':
                user_input = "yes"
            elif Digits == '9':
                user_input = "no"
            else:
                user_input = "yes" if Digits in ['1', '2', '3', '4', '5'] else "no"
            logger.info(f"[{session_id}] Received keypad input: {Digits} -> {user_input}")
        
        if user_input:
            logger.info(f"[{session_id}] Twilio webhook - User input: {user_input}")
            
            user_turn = ConversationTurn(
                session_id=session_id,
                role="user",
                message=user_input,
                timestamp=datetime.utcnow()
            )
            db.add(user_turn)
            await db.commit()
            
            bot_response = await conversation_engine.process_user_input(user_input)
            bot_message = bot_response["message"]
            is_complete = bot_response.get("is_complete", False)
            
            assistant_turn = ConversationTurn(
                session_id=session_id,
                role="assistant",
                message=bot_message,
                timestamp=datetime.utcnow()
            )
            db.add(assistant_turn)
            
            if is_complete:
                if bot_type_enum == BotType.LEAD_QUALIFIER:
                    answers = conversation_engine.get_answers()
                    lead_record = LeadQualificationRecord(
                        session_id=session_id,
                        owns_home=answers.get("q1"),
                        budget_over_10k=answers.get("q2"),
                        start_within_3_months=answers.get("q3"),
                        classification=bot_response["classification"]
                    )
                    db.add(lead_record)
                elif bot_type_enum == BotType.LOAN_ELIGIBILITY:
                    answers = conversation_engine.get_answers()
                    loan_record = LoanApplicationRecord(
                        session_id=session_id,
                        is_salaried=answers.get("q1"),
                        salary_above_25k=answers.get("q2"),
                        in_metro_city=answers.get("q3"),
                        eligible=bot_response["classification"]
                    )
                    db.add(loan_record)
                
                session.status = CallStatus.COMPLETED.value
                session.end_time = datetime.utcnow()
                if session.start_time:
                    duration = (session.end_time - session.start_time).total_seconds()
                    session.total_duration_seconds = duration
                
                await db.commit()
                
                if session_id in phone_call_sessions:
                    del phone_call_sessions[session_id]
                
                response.say(bot_message, voice='alice', language='en-US')
                response.say("Thank you. Goodbye.", voice='alice', language='en-US')
                response.hangup()
                
                logger.info(f"[{session_id}] Twilio call completed - Classification: {bot_response.get('classification')}")
                return Response(content=str(response), media_type="application/xml")
            else:
                response.say(bot_message, voice='alice', language='en-US')
                
                gather = Gather(
                    input='speech dtmf',
                    language='en-US',
                    speech_timeout='3',
                    action=f'/twilio/voice/{bot_type}/{session_id}',
                    method='POST',
                    num_digits=1
                )
                response.append(gather)
                
                response.say("I didn't catch that. Please say yes or no, or press 1 for yes, 9 for no.", voice='alice', language='en-US')
                response.redirect(f'/twilio/voice/{bot_type}/{session_id}')
                
                await db.commit()
                return Response(content=str(response), media_type="application/xml")
        else:
            logger.warning(f"[{session_id}] Twilio webhook - No user input received")
            response.say("I didn't catch that. Please say yes or no, or press 1 for yes, 9 for no.", voice='alice', language='en-US')
            
            gather = Gather(
                input='speech dtmf',
                language='en-US',
                speech_timeout='3',
                action=f'/twilio/voice/{bot_type}/{session_id}',
                method='POST',
                num_digits=1
            )
            response.append(gather)
            
            response.redirect(f'/twilio/voice/{bot_type}/{session_id}')
            return Response(content=str(response), media_type="application/xml")
            
    except Exception as e:
        logger.error(f"Error in Twilio voice webhook: {e}", exc_info=True)
        response = VoiceResponse()
        response.say("An error occurred. Please try again later. Goodbye.", voice='alice', language='en-US')
        response.hangup()
        return Response(content=str(response), media_type="application/xml")


@app.post("/twilio/status/{session_id}")
async def twilio_call_status_webhook(
    session_id: str,
    CallSid: str = Form(None),
    CallStatus: str = Form(None),
    db: AsyncSession = Depends(get_db)
):
    logger.info(f"[{session_id}] Twilio call status update: {CallStatus} for call {CallSid}")
    
    if CallStatus in ['completed', 'failed', 'busy', 'no-answer']:
        result = await db.execute(
            select(CallSession).where(CallSession.session_id == session_id)
        )
        session = result.scalar_one_or_none()
        
        if session and session.status != CallStatus.COMPLETED.value:
            session.status = CallStatus.DISCONNECTED.value
            session.end_time = datetime.utcnow()
            if session.start_time:
                duration = (session.end_time - session.start_time).total_seconds()
                session.total_duration_seconds = duration
            await db.commit()
        
        if session_id in phone_call_sessions:
            del phone_call_sessions[session_id]
    
    return Response(content="OK", media_type="text/plain")


@app.get("/api/calls/status/{call_sid}")
async def get_call_status(call_sid: str):
    """Get status of a phone call"""
    if not telephony_service.is_enabled():
        raise HTTPException(status_code=400, detail="Twilio not configured")
    
    status = await telephony_service.get_call_status(call_sid)
    if status is None:
        raise HTTPException(status_code=404, detail="Call not found")
    
    return {"call_sid": call_sid, "status": status}


@app.get("/stats")
async def get_global_stats(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(func.count(CallSession.id)))
    total_sessions = result.scalar()
    
    result = await db.execute(
        select(CallSession.bot_type, func.count(CallSession.id))
        .group_by(CallSession.bot_type)
    )
    sessions_by_type = {row[0]: row[1] for row in result.all()}
    
    # Response times not stored in DB - return default values
    avg_response_time = 0
    
    # Active connections
    active_sessions = connection_manager.get_stats()
    
    return {
        "total_sessions": total_sessions,
        "sessions_by_bot_type": sessions_by_type,
        "avg_response_time_ms": 0,  # Not stored in DB
        "target_response_time_ms": settings.target_response_time_ms,
        "active_connections": active_sessions["total_active"],
        "target_met": True  # Not tracked in DB
    }


@app.websocket("/ws/{bot_type}/{session_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    bot_type: str,
    session_id: str,
    db: AsyncSession = Depends(get_db)
):
    """WebSocket endpoint for real-time conversation"""
    
    try:
        bot_type_enum = BotType(bot_type)
    except ValueError:
        await websocket.close(code=1003, reason="Invalid bot type")
        return
    
    await connection_manager.connect(websocket, session_id, bot_type)
    
    result = await db.execute(
        select(CallSession).where(CallSession.session_id == session_id)
    )
    session = result.scalar_one_or_none()
    
    if session:
        session.status = CallStatus.IN_PROGRESS.value
        await db.commit()
    
    conversation_engine = ConversationEngine(bot_type_enum, session_id)
    
    try:
        greeting_response = await conversation_engine.start_conversation()
        await connection_manager.send_message(session_id, {
            "type": "message",
            "role": "assistant",
            "content": greeting_response["message"],
            "metadata": greeting_response,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        greeting_turn = ConversationTurn(
            session_id=session_id,
            role="assistant",
            message=greeting_response["message"],
            timestamp=datetime.utcnow()
        )
        db.add(greeting_turn)
        await db.commit()
        
        while True:
            data = await connection_manager.receive_message(websocket, session_id)
            
            if data is None:
                break
            
            user_message = data.get("content") or data.get("message", "")
            
            if not user_message:
                continue
            
            turn_start_time = datetime.utcnow()
            
            logger.info(f"[{session_id}] USER: {user_message}")
            
            # Save user message
            user_turn = ConversationTurn(
                session_id=session_id,
                role="user",
                message=user_message,
                timestamp=turn_start_time
            )
            db.add(user_turn)
            await db.commit()
            
            response = await conversation_engine.process_user_input(user_message)
            
            turn_end_time = datetime.utcnow()
            total_turn_time_ms = (turn_end_time - turn_start_time).total_seconds() * 1000
            
            response_time = response.get('response_time_ms', 0)
            target_met = response_time < settings.target_response_time_ms
            
            logger.info(
                f"[{session_id}] ASSISTANT: {response['message'][:50]}..."
            )
            
            logger.debug(
                f"[{session_id}] PERFORMANCE BREAKDOWN:\n"
                f"  Total Turn Time: {total_turn_time_ms:.2f}ms\n"
                f"  Conversation Engine: {response_time:.2f}ms\n"
                f"  Target (<{settings.target_response_time_ms}ms): {'✅ MET' if target_met else '❌ EXCEEDED'}\n"
                f"  Question: {response.get('question_number', 0)}/{response.get('total_questions', 0)}\n"
                f"  State: {response.get('state', 'unknown')}\n"
                f"  Complete: {response.get('is_complete', False)}"
            )
            
            if not target_met:
                logger.warning(
                    f"[{session_id}] ⚠️  PERFORMANCE WARNING: "
                    f"Response time {response_time:.2f}ms exceeds target {settings.target_response_time_ms}ms"
                )
            
            await connection_manager.send_message(session_id, {
                "type": "message",
                "role": "assistant",
                "content": response["message"],
                "metadata": response,
                "timestamp": datetime.utcnow().isoformat()
            })
            
            assistant_turn = ConversationTurn(
                session_id=session_id,
                role="assistant",
                message=response["message"],
                timestamp=datetime.utcnow()
            )
            db.add(assistant_turn)
            await db.commit()
            
            if response["is_complete"]:
                if bot_type_enum == BotType.LEAD_QUALIFIER:
                    answers = conversation_engine.get_answers()
                    lead_record = LeadQualificationRecord(
                        session_id=session_id,
                        owns_home=answers.get("q1"),
                        budget_over_10k=answers.get("q2"),
                        start_within_3_months=answers.get("q3"),
                        classification=response["classification"]
                    )
                    db.add(lead_record)
                elif bot_type_enum == BotType.LOAN_ELIGIBILITY:
                    answers = conversation_engine.get_answers()
                    loan_record = LoanApplicationRecord(
                        session_id=session_id,
                        is_salaried=answers.get("q1"),
                        salary_above_25k=answers.get("q2"),
                        in_metro_city=answers.get("q3"),
                        eligible=response["classification"]
                    )
                    db.add(loan_record)
                
                if session:
                    session.status = CallStatus.COMPLETED.value
                    session.end_time = datetime.utcnow()
                    if session.start_time:
                        duration = (session.end_time - session.start_time).total_seconds()
                        session.total_duration_seconds = duration
                
                await db.commit()
                
                total_duration = session.total_duration_seconds if session else 0
                logger.info(
                    f"[{session_id}] SESSION COMPLETE:\n"
                    f"  Classification: {response['classification']}\n"
                    f"  Total Duration: {total_duration:.1f}s"
                )
                
                # Send completion message
                await connection_manager.send_message(session_id, {
                    "type": "conversation_complete",
                    "classification": response["classification"],
                    "timestamp": datetime.utcnow().isoformat()
                })
                
                logger.info(
                    f"[{session_id}] Conversation complete - Classification: {response['classification']}"
                )
                
                break
    
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected: {session_id}")
    except Exception as e:
        logger.error(f"Error in WebSocket handler: {e}", exc_info=True)
    finally:
        await connection_manager.disconnect(session_id)
        
        if session and session.status != CallStatus.COMPLETED.value:
            session.status = CallStatus.DISCONNECTED.value
            session.end_time = datetime.utcnow()
            await db.commit()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug
    )

