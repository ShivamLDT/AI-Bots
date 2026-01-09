"""LLM Service Integration Layer"""
import time
from typing import List, Dict, Optional
from openai import AsyncOpenAI
from loguru import logger
from app.config import settings


class LLMService:
    """Handles interactions with OpenAI LLM"""
    
    def __init__(self):
        self.model = settings.llm_model
        self.temperature = settings.llm_temperature
        self.max_tokens = settings.llm_max_tokens
        
        # Initialize OpenAI client
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        
        logger.info(f"LLM Service initialized with model: {self.model}")
    
    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        stream: bool = False
    ) -> tuple[str, float]:
        """
        Generate a response from the LLM
        
        Args:
            messages: List of conversation messages
            system_prompt: Optional system prompt
            stream: Whether to stream the response
        
        Returns:
            Tuple of (response_text, response_time_ms)
        """
        start_time = time.time()
        
        try:
            response = await self._generate_openai(messages, system_prompt, stream)
            response_time_ms = (time.time() - start_time) * 1000
            
            # Detailed LLM performance logging
            target_met = response_time_ms < settings.target_response_time_ms
            status_emoji = "✅" if target_met else "⚠️"
            
            logger.debug(
                f"LLM PERFORMANCE:\n"
                f"  Model: {self.model}\n"
                f"  Response Time: {response_time_ms:.2f}ms\n"
                f"  Target (<{settings.target_response_time_ms}ms): {status_emoji} {'MET' if target_met else 'EXCEEDED'}\n"
                f"  Stream: {stream}\n"
                f"  Max Tokens: {self.max_tokens}"
            )
            
            if not target_met:
                logger.warning(
                    f"⚠️  LLM response time ({response_time_ms:.2f}ms) exceeded target "
                    f"({settings.target_response_time_ms}ms) | Model: {self.model}"
                )
            
            return response, response_time_ms
            
        except Exception as e:
            logger.error(f"Error generating LLM response: {e}")
            # Fallback response
            fallback = "I apologize, but I'm having trouble processing that. Could you please repeat?"
            return fallback, (time.time() - start_time) * 1000
    
    async def _generate_openai(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str],
        stream: bool
    ) -> str:
        """Generate response using OpenAI"""
        formatted_messages = []
        
        if system_prompt:
            formatted_messages.append({"role": "system", "content": system_prompt})
        
        formatted_messages.extend(messages)
        
        if stream and settings.streaming_enabled:
            # Streaming response
            full_response = ""
            stream_response = await self.client.chat.completions.create(
                model=self.model,
                messages=formatted_messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                stream=True
            )
            async for chunk in stream_response:
                if chunk.choices[0].delta.content:
                    full_response += chunk.choices[0].delta.content
            return full_response
        else:
            # Non-streaming response
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=formatted_messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens
            )
            return response.choices[0].message.content
    
    async def extract_yes_no(self, user_input: str) -> Optional[bool]:
        """
        Extract YES/NO from user input using LLM
        Handles variations including Hinglish
        
        Returns:
            True for YES, False for NO, None for unclear
        """
        system_prompt = """You are a classification assistant. Your job is to determine if the user's response means YES or NO.

Consider these as YES:
- yes, yeah, yep, sure, okay, ok, correct, right, absolutely
- haan, ha, bilkul, theek hai, sahi hai

Consider these as NO:
- no, nope, nah, not really, incorrect, wrong
- nahi, nahin, na, nai

Respond with ONLY one word: "YES", "NO", or "UNCLEAR" if you cannot determine."""
        
        messages = [{"role": "user", "content": f"User said: '{user_input}'"}]
        
        try:
            # Don't stream for YES/NO extraction (small response, needs to be fast)
            response, _ = await self.generate_response(messages, system_prompt, stream=False)
            response = response.strip().upper()
            
            if "YES" in response:
                return True
            elif "NO" in response:
                return False
            else:
                return None
        except Exception as e:
            logger.error(f"Error extracting yes/no: {e}")
            return None
    
    async def detect_language(self, text: str) -> str:
        """
        Detect if user is speaking in English, Hindi, or Hinglish
        
        Returns:
            "english", "hindi", or "hinglish"
        """
        # Simple heuristic: check for Hindi/Devanagari characters
        hindi_chars = sum(1 for c in text if '\u0900' <= c <= '\u097F')
        
        if hindi_chars > len(text) * 0.3:
            return "hindi"
        elif hindi_chars > 0:
            return "hinglish"
        else:
            # Check for common Hinglish words
            hinglish_words = ['haan', 'nahi', 'theek', 'hai', 'kya', 'nahin', 'bilkul']
            text_lower = text.lower()
            if any(word in text_lower for word in hinglish_words):
                return "hinglish"
            return "english"


# Global LLM service instance
llm_service = LLMService()

