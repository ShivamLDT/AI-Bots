"""Configuration management using Pydantic Settings"""
from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field, ConfigDict


class Settings(BaseSettings):
    model_config = ConfigDict(
        extra='ignore',  # Ignore extra fields in .env (like old speech_stt_provider, etc.)
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False
    )
    # Application Settings
    app_name: str = Field(default="Voice AI Bot", alias="APP_NAME")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    debug: bool = Field(default=True, alias="DEBUG")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")
    
    # LLM Configuration (OpenAI)
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    llm_temperature: float = Field(default=0.7, alias="LLM_TEMPERATURE")
    llm_max_tokens: int = Field(default=150, alias="LLM_MAX_TOKENS")
    streaming_enabled: bool = Field(default=True, alias="STREAMING_ENABLED")
    
    # Telephony Configuration
    telephony_provider: str = Field(default="twilio", alias="TELEPHONY_PROVIDER")
    twilio_account_sid: str = Field(default="", alias="TWILIO_ACCOUNT_SID")
    twilio_auth_token: str = Field(default="", alias="TWILIO_AUTH_TOKEN")
    twilio_phone_number: str = Field(default="", alias="TWILIO_PHONE_NUMBER")
    twilio_webhook_base_url: str = Field(
        default="http://localhost:8000",
        alias="TWILIO_WEBHOOK_BASE_URL"
    )
    retell_api_key: str = Field(default="", alias="RETELL_API_KEY")
    vapi_api_key: str = Field(default="", alias="VAPI_API_KEY")
    
    # Database Configuration
    database_url: str = Field(
        default="sqlite+aiosqlite:///./voice_bot.db",
        alias="DATABASE_URL"
    )
    
    # Performance Settings
    target_response_time_ms: int = Field(default=800, alias="TARGET_RESPONSE_TIME_MS")
    websocket_timeout_seconds: int = Field(default=30, alias="WEBSOCKET_TIMEOUT_SECONDS")
    max_clarification_attempts: int = Field(default=2, alias="MAX_CLARIFICATION_ATTEMPTS")
    connection_pool_size: int = Field(default=10, alias="CONNECTION_POOL_SIZE")
    
    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_file: str = Field(default="voice_bot.log", alias="LOG_FILE")
    
    # Security
    secret_key: str = Field(default="change-me-in-production", alias="SECRET_KEY")
    allowed_origins: str = Field(
        default="http://localhost:3000,http://localhost:8000",
        alias="ALLOWED_ORIGINS"
    )
    
    # Bot Configuration
    lead_qualifier_company_name: str = Field(
        default="HomeReno Solutions",
        alias="LEAD_QUALIFIER_COMPANY_NAME"
    )
    loan_company_name: str = Field(default="QuickRupee", alias="LOAN_COMPANY_NAME")
    
    # Speech Configuration (Local/Open Source)
    whisper_model_size: str = Field(default="small", alias="WHISPER_MODEL_SIZE")  # tiny, base, small, medium
    
    @property
    def allowed_origins_list(self) -> List[str]:
        """Parse allowed origins into a list"""
        return [origin.strip() for origin in self.allowed_origins.split(",")]


# Global settings instance
settings = Settings()

