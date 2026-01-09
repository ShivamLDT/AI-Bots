"""Loan Eligibility Voice Bot Implementation"""
from typing import Optional
from loguru import logger
from app.config import settings


class LoanEligibilityBot:
    """
    Personal Loan Eligibility Bot for QuickRupee
    
    Asks 3 questions:
    1. Are you a salaried employee?
    2. Is your monthly in-hand salary above ₹25,000?
    3. Do you reside in a metro city like Delhi, Mumbai, or Bangalore?
    
    All YES = Eligible
    Any NO = Ineligible
    """
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.company_name = settings.loan_company_name
        self.total_questions = 3
        
        # Define questions
        self.questions = {
            1: "Are you a salaried employee?",
            2: "Is your monthly in-hand salary above ₹25,000?",
            3: "Do you reside in a metro city like Delhi, Mumbai, or Bangalore?"
        }
        
        # Metro cities for reference
        self.metro_cities = [
            "delhi", "mumbai", "bangalore", "bengaluru", "hyderabad",
            "chennai", "kolkata", "pune", "ahmedabad"
        ]
        
        logger.info(f"Loan Eligibility Bot initialized for session: {session_id}")
    
    async def get_greeting(self) -> str:
        """Get initial greeting message"""
        return (
            f"Hello! This is {self.company_name}. I'll help check your eligibility "
            f"for a personal loan. May I ask you 3 quick questions? It will only "
            f"take a minute."
        )
    
    async def get_next_question(self, question_number: int) -> str:
        """Get the next question in the flow"""
        if question_number in self.questions:
            return self.questions[question_number]
        return "Thank you for providing that information."
    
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
            True to continue, False to end (ineligible)
        """
        # Any NO answer makes the applicant ineligible
        if not answer:
            logger.info(
                f"Session {self.session_id}: Ineligible at question {question_number} "
                f"(answer: NO)"
            )
            return False
        
        return True
    
    async def get_disqualification_message(self) -> str:
        """Get message for ineligible applicants"""
        return (
            "Thank you for your interest. Unfortunately, you don't meet our current "
            "eligibility criteria. We'll notify you when our requirements change. "
            "Have a great day!"
        )
    
    async def get_success_message(self) -> str:
        """Get message for eligible applicants"""
        return (
            "Great news! You're eligible for a personal loan with us. "
            "Our agent will call you back within 10 minutes to discuss the next steps. "
            "Thank you for choosing {self.company_name}!"
        )
    
    async def get_disqualification_classification(self) -> str:
        """Get classification for ineligible applicants"""
        return "ineligible"
    
    async def get_success_classification(self) -> str:
        """Get classification for eligible applicants"""
        return "eligible"
    
    async def ask_for_clarification(self) -> str:
        """Ask user to clarify their response"""
        return (
            "I didn't quite understand that. Could you please answer with yes or no?"
        )
    
    async def handle_unclear_response_max_attempts(self) -> str:
        """Handle case when max clarification attempts reached"""
        return (
            "I'm having difficulty understanding your response. "
            "One of our agents will reach out to you shortly to complete your "
            "application. Thank you for your patience!"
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
        return f"""You are a loan eligibility screening agent for {self.company_name}, a digital lending platform. 
Your job is to quickly assess caller eligibility through 3 specific yes/no questions.

STRICT RULES:
1. Ask questions ONE AT A TIME in sequence
2. Wait for clear YES/NO before proceeding
3. Be empathetic but professional
4. Keep responses under 25 words
5. Never discuss loan amounts, interest rates, or terms
6. Handle Hinglish naturally (many customers mix Hindi-English)

QUESTIONS (exact order):
1. "Are you a salaried employee?"
2. "Is your monthly in-hand salary above ₹25,000?"
3. "Do you reside in a metro city like Delhi, Mumbai, or Bangalore?"

CLASSIFICATION:
- All YES = Eligible (agent callback in 10 mins)
- Any NO = Ineligible (polite rejection)

Be warm and understanding, especially when delivering rejection. Use simple language."""

