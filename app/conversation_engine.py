"""Conversation Engine - Core conversation flow logic"""
import time
from typing import Dict, Optional, List
from datetime import datetime
from loguru import logger
from app.models import ConversationState, BotType
from app.llm_service import llm_service
from app.config import settings


class ConversationEngine:
    """Manages conversation flow and state for voice bots"""
    
    def __init__(self, bot_type: BotType, session_id: str):
        self.bot_type = bot_type
        self.session_id = session_id
        self.state = ConversationState(
            session_id=session_id,
            bot_type=bot_type,
            current_question=0,
            answers={},
            conversation_history=[],
            clarification_attempts=0,
            is_complete=False,
            classification=None
        )
        
        # Load bot-specific configuration
        if bot_type == BotType.LEAD_QUALIFIER:
            from case_studies.lead_qualifier import LeadQualifierBot
            self.bot = LeadQualifierBot(session_id)
        elif bot_type == BotType.LOAN_ELIGIBILITY:
            from case_studies.loan_eligibility import LoanEligibilityBot
            self.bot = LoanEligibilityBot(session_id)
        else:
            raise ValueError(f"Unknown bot type: {bot_type}")
        
        logger.info(f"Conversation engine initialized for {bot_type.value} - {session_id}")
    
    async def start_conversation(self) -> Dict:
        """
        Start the conversation with greeting
        
        Returns:
            Dict with greeting message and metadata
        """
        greeting = await self.bot.get_greeting()
        
        # Add to history
        self.state.conversation_history.append({
            "role": "assistant",
            "content": greeting,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        return {
            "message": greeting,
            "role": "assistant",
            "state": "greeting",
            "question_number": 0,
            "total_questions": self.bot.total_questions
        }
    
    async def process_user_input(self, user_message: str) -> Dict:
        """
        Process user input and generate appropriate response
        
        Args:
            user_message: User's spoken/typed message
        
        Returns:
            Dict with response message and metadata
        """
        total_start_time = time.time()
        
        # Add user message to history
        self.state.conversation_history.append({
            "role": "user",
            "content": user_message,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        # Check if conversation is complete
        if self.state.is_complete:
            response = "Thank you! This conversation has been completed."
            metadata = {
                "state": "completed",
                "classification": self.state.classification
            }
        else:
            # Extract YES/NO if we're expecting an answer
            if self.state.current_question > 0 and self.state.current_question <= self.bot.total_questions:
                # Time YES/NO extraction (LLM call)
                extract_start = time.time()
                answer = await self._extract_answer(user_message)
                extract_time = (time.time() - extract_start) * 1000
                
                logger.debug(
                    f"[{self.session_id}] YES/NO Extraction: {extract_time:.2f}ms | "
                    f"Input: '{user_message[:30]}...' | Result: {answer}"
                )
                
                if answer is None:
                    # Unclear response - ask for clarification
                    self.state.clarification_attempts += 1
                    
                    if self.state.clarification_attempts >= settings.max_clarification_attempts:
                        # Too many clarification attempts - move to next question or end
                        response = await self.bot.handle_unclear_response_max_attempts()
                        metadata = {"state": "unclear_max_attempts"}
                    else:
                        response = await self.bot.ask_for_clarification()
                        metadata = {
                            "state": "clarification",
                            "attempts": self.state.clarification_attempts
                        }
                else:
                    # Clear answer received
                    self.state.clarification_attempts = 0
                    response, metadata = await self._process_answer(answer)
            else:
                # First interaction or special case
                response, metadata = await self.bot.handle_initial_response(user_message)
                self.state.current_question = 1
        
        # Add assistant response to history
        self.state.conversation_history.append({
            "role": "assistant",
            "content": response,
            "timestamp": datetime.utcnow().isoformat()
        })
        
        total_response_time_ms = (time.time() - total_start_time) * 1000
        
        # Log detailed breakdown in debug mode
        logger.debug(
            f"[{self.session_id}] CONVERSATION ENGINE BREAKDOWN:\n"
            f"  Total Processing: {total_response_time_ms:.2f}ms\n"
            f"  Current Question: {self.state.current_question}/{self.bot.total_questions}\n"
            f"  Clarification Attempts: {self.state.clarification_attempts}\n"
            f"  State: {metadata.get('state', 'unknown')}\n"
            f"  Complete: {self.state.is_complete}"
        )
        
        return {
            "message": response,
            "role": "assistant",
            "response_time_ms": total_response_time_ms,
            "question_number": self.state.current_question,
            "total_questions": self.bot.total_questions,
            "is_complete": self.state.is_complete,
            "classification": self.state.classification,
            **metadata
        }
    
    async def _extract_answer(self, user_message: str) -> Optional[bool]:
        """
        Extract YES/NO answer from user message
        
        Returns:
            True for YES, False for NO, None for unclear
        """
        return await llm_service.extract_yes_no(user_message)
    
    async def _process_answer(self, answer: bool) -> tuple[str, Dict]:
        """
        Process a clear YES/NO answer
        
        Args:
            answer: True for YES, False for NO
        
        Returns:
            Tuple of (response_message, metadata)
        """
        # Store the answer
        question_key = f"q{self.state.current_question}"
        self.state.answers[question_key] = answer
        
        # Check if this is a disqualifying answer
        should_continue = await self.bot.should_continue_after_answer(
            self.state.current_question,
            answer
        )
        
        if not should_continue:
            # Disqualified - end conversation
            self.state.is_complete = True
            self.state.classification = await self.bot.get_disqualification_classification()
            response = await self.bot.get_disqualification_message()
            metadata = {
                "state": "disqualified",
                "classification": self.state.classification
            }
        elif self.state.current_question >= self.bot.total_questions:
            # All questions answered successfully
            self.state.is_complete = True
            self.state.classification = await self.bot.get_success_classification()
            response = await self.bot.get_success_message()
            metadata = {
                "state": "qualified",
                "classification": self.state.classification
            }
        else:
            # Continue to next question
            self.state.current_question += 1
            response = await self.bot.get_next_question(self.state.current_question)
            metadata = {
                "state": "questioning",
                "question_number": self.state.current_question
            }
        
        return response, metadata
    
    def get_conversation_history(self) -> List[Dict]:
        """Get full conversation history"""
        return self.state.conversation_history
    
    def get_state(self) -> ConversationState:
        """Get current conversation state"""
        return self.state
    
    def get_answers(self) -> Dict[str, Optional[bool]]:
        """Get all answers collected so far"""
        return self.state.answers
    
    def is_complete(self) -> bool:
        """Check if conversation is complete"""
        return self.state.is_complete
    
    def get_classification(self) -> Optional[str]:
        """Get final classification"""
        return self.state.classification

