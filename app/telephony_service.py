"""Telephony Service Integration (Twilio/Retell AI)"""
from typing import Optional
from twilio.rest import Client as TwilioClient
from loguru import logger
from app.config import settings


class TelephonyService:
    """Handles telephony operations (call initiation, transfer, termination)"""
    
    def __init__(self):
        self.provider = settings.telephony_provider
        
        if self.provider == "twilio":
            if settings.twilio_account_sid and settings.twilio_auth_token:
                self.client = TwilioClient(
                    settings.twilio_account_sid,
                    settings.twilio_auth_token
                )
                logger.info("Twilio client initialized")
            else:
                logger.warning("Twilio credentials not provided - telephony features disabled")
                self.client = None
        else:
            logger.warning(f"Telephony provider '{self.provider}' not fully implemented")
            self.client = None
    
    async def initiate_call(
        self,
        to_number: str,
        bot_type: str,
        callback_url: Optional[str] = None
    ) -> Optional[str]:
        """
        Initiate an outbound call
        
        Args:
            to_number: Phone number to call
            bot_type: Type of bot (lead_qualifier or loan_eligibility)
            callback_url: URL for call status callbacks
        
        Returns:
            Call SID if successful, None otherwise
        """
        if not self.client:
            logger.warning("Telephony client not initialized - call not placed")
            return None
        
        try:
            if self.provider == "twilio":
                status_callback_url = None
                if callback_url:
                    parts = callback_url.split('/')
                    if 'twilio' in parts:
                        twilio_idx = parts.index('twilio')
                        base_url = '/'.join(parts[:twilio_idx+1])
                        session_id = parts[-1] if len(parts) > twilio_idx + 3 else None
                        if session_id:
                            status_callback_url = f"{base_url}/status/{session_id}"
                
                call = self.client.calls.create(
                    to=to_number,
                    from_=settings.twilio_phone_number,
                    url=callback_url,
                    method='POST',
                    status_callback=status_callback_url,
                    status_callback_method='POST',
                    status_callback_event=['initiated', 'ringing', 'answered', 'completed', 'failed', 'busy', 'no-answer']
                )
                logger.info(f"Call initiated to {to_number}: {call.sid}")
                return call.sid
        except Exception as e:
            logger.error(f"Error initiating call: {e}")
            return None
    
    async def transfer_call(self, call_sid: str, transfer_number: str) -> bool:
        """
        Transfer an active call to another number
        
        Args:
            call_sid: Current call SID
            transfer_number: Number to transfer to
        
        Returns:
            True if successful, False otherwise
        """
        if not self.client:
            logger.warning("Telephony client not initialized - transfer not performed")
            return False
        
        try:
            if self.provider == "twilio":
                call = self.client.calls(call_sid).update(
                    url=f"https://your-domain.com/transfer/{transfer_number}",
                    method='POST'
                )
                logger.info(f"Call {call_sid} transferred to {transfer_number}")
                return True
        except Exception as e:
            logger.error(f"Error transferring call: {e}")
            return False
    
    async def end_call(self, call_sid: str) -> bool:
        """
        End an active call
        
        Args:
            call_sid: Call SID to terminate
        
        Returns:
            True if successful, False otherwise
        """
        if not self.client:
            logger.warning("Telephony client not initialized - end call not performed")
            return False
        
        try:
            if self.provider == "twilio":
                call = self.client.calls(call_sid).update(status='completed')
                logger.info(f"Call {call_sid} ended")
                return True
        except Exception as e:
            logger.error(f"Error ending call: {e}")
            return False
    
    async def get_call_status(self, call_sid: str) -> Optional[str]:
        """
        Get current status of a call
        
        Args:
            call_sid: Call SID to check
        
        Returns:
            Call status string or None
        """
        if not self.client:
            return None
        
        try:
            if self.provider == "twilio":
                call = self.client.calls(call_sid).fetch()
                return call.status
        except Exception as e:
            logger.error(f"Error fetching call status: {e}")
            return None
    
    def generate_twiml_response(self, message: str) -> str:
        """
        Generate TwiML response for Twilio
        
        Args:
            message: Message to speak
        
        Returns:
            TwiML XML string
        """
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="alice">{message}</Say>
    <Pause length="3"/>
</Response>"""
    
    def is_enabled(self) -> bool:
        """Check if telephony service is enabled and configured"""
        return self.client is not None


telephony_service = TelephonyService()

