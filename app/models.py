"""Database models and Pydantic schemas"""
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Float, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


# Enums
class BotType(str, Enum):
    LEAD_QUALIFIER = "lead_qualifier"
    LOAN_ELIGIBILITY = "loan_eligibility"


class CallStatus(str, Enum):
    INITIATED = "initiated"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    DISCONNECTED = "disconnected"


class LeadClassification(str, Enum):
    HOT_LEAD = "hot_lead"
    DISQUALIFIED = "disqualified"
    INCOMPLETE = "incomplete"


class LoanEligibility(str, Enum):
    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    INCOMPLETE = "incomplete"


# SQLAlchemy Models
class CallSession(Base):
    __tablename__ = "call_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(255), unique=True, index=True)
    bot_type = Column(String(50), index=True)
    phone_number = Column(String(20), nullable=True)
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    status = Column(String(20), default=CallStatus.INITIATED.value)
    total_duration_seconds = Column(Float, nullable=True)
    
    # Relationships
    turns = relationship("ConversationTurn", back_populates="session", cascade="all, delete-orphan")
    lead_qualification = relationship("LeadQualificationRecord", back_populates="session", uselist=False)
    loan_application = relationship("LoanApplicationRecord", back_populates="session", uselist=False)
    metrics = relationship("PerformanceMetric", back_populates="session", cascade="all, delete-orphan")


class ConversationTurn(Base):
    __tablename__ = "conversation_turns"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(255), ForeignKey("call_sessions.session_id"))
    role = Column(String(20))  # 'user' or 'assistant'
    message = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    response_time_ms = Column(Float, nullable=True)
    
    session = relationship("CallSession", back_populates="turns")


class LeadQualificationRecord(Base):
    __tablename__ = "lead_qualifications"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(255), ForeignKey("call_sessions.session_id"), unique=True)
    owns_home = Column(Boolean, nullable=True)
    budget_over_10k = Column(Boolean, nullable=True)
    start_within_3_months = Column(Boolean, nullable=True)
    classification = Column(String(20), default=LeadClassification.INCOMPLETE.value)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    session = relationship("CallSession", back_populates="lead_qualification")


class LoanApplicationRecord(Base):
    __tablename__ = "loan_applications"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(255), ForeignKey("call_sessions.session_id"), unique=True)
    is_salaried = Column(Boolean, nullable=True)
    salary_above_25k = Column(Boolean, nullable=True)
    in_metro_city = Column(Boolean, nullable=True)
    city_name = Column(String(100), nullable=True)
    eligible = Column(String(20), default=LoanEligibility.INCOMPLETE.value)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    session = relationship("CallSession", back_populates="loan_application")


class PerformanceMetric(Base):
    __tablename__ = "performance_metrics"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(255), ForeignKey("call_sessions.session_id"))
    metric_name = Column(String(50))
    metric_value = Column(Float)
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    session = relationship("CallSession", back_populates="metrics")


# Pydantic Models (Request/Response)
class MessageRequest(BaseModel):
    session_id: str
    message: str
    timestamp: Optional[datetime] = None


class MessageResponse(BaseModel):
    session_id: str
    message: str
    role: str = "assistant"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    response_time_ms: float
    metadata: Optional[Dict[str, Any]] = None


class CallSessionCreate(BaseModel):
    bot_type: BotType
    phone_number: Optional[str] = None


class CallSessionResponse(BaseModel):
    session_id: str
    bot_type: str
    status: str
    start_time: datetime
    
    class Config:
        from_attributes = True


class ConversationState(BaseModel):
    session_id: str
    bot_type: BotType
    current_question: int = 0
    answers: Dict[str, Optional[bool]] = {}
    conversation_history: List[Dict[str, str]] = []
    clarification_attempts: int = 0
    is_complete: bool = False
    classification: Optional[str] = None


class LeadQualificationResult(BaseModel):
    session_id: str
    owns_home: Optional[bool]
    budget_over_10k: Optional[bool]
    start_within_3_months: Optional[bool]
    classification: LeadClassification
    reasoning: Optional[str] = None


class LoanEligibilityResult(BaseModel):
    session_id: str
    is_salaried: Optional[bool]
    salary_above_25k: Optional[bool]
    in_metro_city: Optional[bool]
    city_name: Optional[str]
    eligible: LoanEligibility
    reasoning: Optional[str] = None


class PerformanceStats(BaseModel):
    session_id: str
    avg_response_time_ms: float
    max_response_time_ms: float
    min_response_time_ms: float
    total_turns: int
    total_duration_seconds: float
    target_met: bool  # <800ms target

