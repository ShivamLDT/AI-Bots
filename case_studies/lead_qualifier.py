"""Lead Qualifier Voice Bot Implementation"""
from typing import Optional
from loguru import logger
from app.config import settings


class LeadQualifierBot:
    """
    Lead Qualification Bot for Home Renovation Company
    
    Asks 3 questions:
    1. Do you own your home?
    2. Is your budget over $10,000?
    3. Are you looking to start within 3 months?
    
    All YES = Hot Lead
    Any NO = Disqualified
    """
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.company_name = settings.lead_qualifier_company_name
        self.total_questions = 3
        
        # Define questions
        self.questions = {
            1: "Do you own your home?",
            2: "Is your budget over $10,000?",
            3: "Are you looking to start within 3 months?"
        }
        
        logger.info(f"Lead Qualifier Bot initialized for session: {session_id}")
    
    async def get_greeting(self) -> str:
        """Get initial greeting message"""
        return (
            f"Hello! I'm calling from {self.company_name}. "
            f"I have a few quick questions about your home renovation project. "
            f"This will only take a minute. Shall we begin?"
        )
    
    async def get_next_question(self, question_number: int) -> str:
        """Get the next question in the flow"""
        if question_number in self.questions:
            return self.questions[question_number]
        return "Thank you for your responses."
    
    async def should_continue_after_answer(
        self,
        question_number: int,
        answer: bool
    ) -> bool:
        """
        Determine if conversation should continue after an answer
        
        Args:
            question_number: Which question was just answered
            answer: True for YES, False for NO
        
        Returns:
            True to continue, False to end (disqualify)
        """
        # Any NO answer disqualifies the lead
        if not answer:
            logger.info(
                f"Session {self.session_id}: Disqualified at question {question_number} "
                f"(answer: NO)"
            )
            return False
        
        return True
    
    async def get_disqualification_message(self) -> str:
        """Get message for disqualified leads"""
        return (
            "Thank you for your time. We'll keep your information on file for "
            "future projects. Have a great day!"
        )
    
    async def get_success_message(self) -> str:
        """Get message for qualified hot leads"""
        return (
            "Great! You're an excellent match for our services. "
            "Let me transfer you to one of our specialists who can discuss your "
            "project in detail. Please hold for just a moment."
        )
    
    async def get_disqualification_classification(self) -> str:
        """Get classification for disqualified leads"""
        return "disqualified"
    
    async def get_success_classification(self) -> str:
        """Get classification for successful leads"""
        return "hot_lead"
    
    async def ask_for_clarification(self) -> str:
        """Ask user to clarify their response"""
        return (
            "I didn't quite catch that. Could you please answer with a simple "
            "yes or no?"
        )
    
    async def handle_unclear_response_max_attempts(self) -> str:
        """Handle case when max clarification attempts reached"""
        return (
            "I'm having trouble understanding your response. "
            "Let me have one of our team members give you a call back to discuss "
            "your project. Thank you for your patience!"
        )
    
    async def handle_initial_response(self, user_message: str) -> tuple[str, dict]:
        """
        Handle initial user response to greeting
        
        Returns:
            Tuple of (response_message, metadata)
        """
        # Move to first question
        return self.questions[1], {"state": "questioning"}
    
    def get_system_prompt(self) -> str:
        """Get system prompt for LLM"""
        return f"""You are a professional lead qualification agent for {self.company_name}, a home renovation company. 
Your goal is to ask exactly 3 yes/no questions in a natural, conversational manner.

STRICT RULES:
1. Ask questions ONE AT A TIME
2. Wait for user response before proceeding
3. Only accept YES/NO answers (rephrase if unclear)
4. Keep responses under 20 words
5. Be polite but efficient
6. Never make promises or discuss pricing

QUESTIONS (in order):
1. "Do you own your home?"
2. "Is your budget over $10,000?"
3. "Are you looking to start within 3 months?"

CLASSIFICATION:
- All YES = Hot Lead (transfer to agent)
- Any NO = Politely end call

Maintain a friendly, professional tone. Speak in natural Hinglish if the customer seems more comfortable."""

