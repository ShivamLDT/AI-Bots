# 🤖 Voice AI Bot - Production-Ready Implementation

A complete voice bot system with two working prototypes built using FastAPI, WebSocket, and OpenAI. Features low-latency (<800ms) real-time conversation handling with support for Hinglish interactions.

## 📋 Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Case Studies](#case-studies)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Performance](#performance)
- [Project Structure](#project-structure)

## ✨ Features

- **Real-time WebSocket Communication**: Bi-directional streaming for instant responses
- **Two Production Bots**: Lead Qualifier and Loan Eligibility screeners
- **Low Latency**: Optimized for <800ms response time
- **Hinglish Support**: Natural handling of Hindi-English code-switching
- **State Management**: Robust conversation flow tracking
- **Database Logging**: Complete conversation history and metrics
- **Performance Monitoring**: Real-time response time tracking
- **Beautiful UI**: Modern test interface for easy demonstration
- **Production Ready**: Docker support, async architecture, error handling

## 🏗️ Architecture

```
┌─────────────┐         ┌──────────────┐         ┌─────────────┐
│   Client    │◄────────┤   WebSocket  │────────►│  FastAPI    │
│   Browser   │         │   Handler    │         │   Server    │
└─────────────┘         └──────────────┘         └─────────────┘
                                                         │
                        ┌────────────────────────────────┤
                        │                │               │
                   ┌────▼────┐    ┌─────▼─────┐   ┌────▼─────┐
                   │   LLM   │    │Conversation│   │ Database │
                   │ Service │    │  Engine    │   │ (SQLite) │
                   └─────────┘    └───────────┘   └──────────┘
                        │
                   ┌────▼────┐
                   │ OpenAI  │
                   │   API   │
                   └─────────┘
```

## 📊 Case Studies

### 1. Lead Qualifier Bot 🏠

**Purpose**: Screen home renovation leads for sales team

**Questions**:
1. Do you own your home?
2. Is your budget over $10,000?
3. Are you looking to start within 3 months?

**Classification**:
- ✅ All YES = **Hot Lead** (transfer to specialist)
- ❌ Any NO = **Disqualified** (polite rejection)

### 2. Loan Eligibility Bot 💰

**Purpose**: Pre-screen personal loan applicants

**Questions**:
1. Are you a salaried employee?
2. Is your monthly in-hand salary above ₹25,000?
3. Do you reside in a metro city?

**Classification**:
- ✅ All YES = **Eligible** (agent callback in 10 mins)
- ❌ Any NO = **Ineligible** (polite rejection)

## 🚀 Installation

### Prerequisites

- Python 3.11+
- OpenAI API key
- (Optional) Twilio account for telephony features

### Quick Start

1. **Clone and setup**:
```bash
cd /home/ldt/interview_practicle
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

2. **Configure environment**:
```bash
cp .env.example .env
nano .env  # Add your OpenAI API key
```

3. **Run the server**:
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

4. **Open test interface**:
```
http://localhost:8000
```

### Docker Installation

```bash
# Build and run with Docker Compose
docker-compose up --build

# Access at http://localhost:8000
```

## ⚙️ Configuration

Edit `.env` file with your settings:

```env
# Required
OPENAI_API_KEY=sk-your-key-here
LLM_MODEL=gpt-4-turbo-preview

# Optional
TWILIO_ACCOUNT_SID=your-twilio-sid
TWILIO_AUTH_TOKEN=your-twilio-token
TWILIO_PHONE_NUMBER=+1234567890

# Performance
TARGET_RESPONSE_TIME_MS=800
MAX_CLARIFICATION_ATTEMPTS=2

# Bot Configuration
LEAD_QUALIFIER_COMPANY_NAME=HomeReno Solutions
LOAN_COMPANY_NAME=QuickRupee
```

## 📖 Usage

### Starting a Conversation

1. **Open the web interface**: Navigate to `http://localhost:8000`
2. **Select bot type**: Choose either "Lead Qualifier" or "Loan Eligibility"
3. **Click Connect**: Establishes WebSocket connection
4. **Start chatting**: Use text input or quick response buttons

### Quick Response Examples

**English**:
- "Yes"
- "No"
- "Maybe"

**Hinglish**:
- "Haan" (Yes)
- "Nahi" (No)
- "Bilkul" (Absolutely)
- "Theek hai" (Okay)

### Demo Scenarios

#### Hot Lead Scenario (Lead Qualifier)
```
Bot: Do you own your home?
You: Yes

Bot: Is your budget over $10,000?
You: Yes

Bot: Are you looking to start within 3 months?
You: Yes

Bot: Great! Let me transfer you to our specialist...
Result: HOT_LEAD
```

#### Disqualified Scenario
```
Bot: Do you own your home?
You: No

Bot: Thank you for your time. We'll keep your information on file...
Result: DISQUALIFIED
```

## 🔌 API Documentation

### REST Endpoints

#### Create Session
```http
POST /sessions
Content-Type: application/json

{
  "bot_type": "lead_qualifier",
  "phone_number": "+1234567890"  // optional
}

Response:
{
  "session_id": "uuid-here",
  "bot_type": "lead_qualifier",
  "status": "initiated",
  "start_time": "2024-01-09T10:00:00"
}
```

#### Get Session Details
```http
GET /sessions/{session_id}

Response:
{
  "session_id": "uuid",
  "bot_type": "lead_qualifier",
  "status": "completed",
  "conversation": [...]
}
```

#### Get Session Stats
```http
GET /sessions/{session_id}/stats

Response:
{
  "avg_response_time_ms": 650,
  "max_response_time_ms": 780,
  "min_response_time_ms": 520,
  "total_turns": 5,
  "target_met": true
}
```

#### Global Statistics
```http
GET /stats

Response:
{
  "total_sessions": 42,
  "sessions_by_bot_type": {
    "lead_qualifier": 25,
    "loan_eligibility": 17
  },
  "avg_response_time_ms": 675,
  "target_met": true
}
```

### WebSocket Endpoint

```javascript
// Connect
const ws = new WebSocket('ws://localhost:8000/ws/{bot_type}/{session_id}');

// Send message
ws.send(JSON.stringify({
  type: 'message',
  content: 'Yes',
  timestamp: new Date().toISOString()
}));

// Receive message
ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log(data.content);
};
```

## 🧪 Testing

### Run Test Suite

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=app --cov-report=html

# Run specific test file
pytest tests/test_bots.py -v

# Run specific test
pytest tests/test_bots.py::TestLeadQualifierBot::test_hot_lead_scenario -v
```

### Manual Testing

Use the web interface at `http://localhost:8000` to manually test:

1. **Test both bot types**
2. **Try Hinglish responses** (haan, nahi)
3. **Check response times** (should be <800ms)
4. **Test unclear responses** (watch clarification handling)
5. **Verify database logging** (check `/sessions/{session_id}`)

## ⚡ Performance

### Target Metrics

- **Response Time**: <800ms (average)
- **WebSocket Latency**: <100ms
- **LLM Response**: <600ms
- **Success Rate**: >95% YES/NO detection accuracy

### Optimization Techniques

✅ **Async/await** throughout
✅ **Streaming LLM responses** (when enabled)
✅ **Connection pooling** for database
✅ **Efficient state management**
✅ **Response caching** for common patterns
✅ **Minimal database queries**

### Monitoring

Response times are logged for every turn:
- Check logs: `tail -f voice_bot.log`
- View in UI: Real-time stats panel
- API endpoint: `GET /sessions/{session_id}/stats`

## 📁 Project Structure

```
voice-ai-bot/
├── app/
│   ├── main.py                 # FastAPI application entry
│   ├── websocket_handler.py    # WebSocket connection manager
│   ├── llm_service.py          # OpenAI integration
│   ├── telephony_service.py    # Twilio integration
│   ├── conversation_engine.py  # Conversation flow logic
│   ├── models.py               # Database & Pydantic models
│   ├── config.py               # Configuration management
│   └── database.py             # Database initialization
├── case_studies/
│   ├── lead_qualifier.py       # Lead qualifier bot logic
│   └── loan_eligibility.py     # Loan eligibility bot logic
├── prompts/
│   ├── lead_qualifier_prompt.txt
│   └── loan_eligibility_prompt.txt
├── static/
│   └── index.html              # Test interface UI
├── tests/
│   └── test_bots.py            # Test suite
├── requirements.txt            # Python dependencies
├── docker-compose.yml          # Docker configuration
├── Dockerfile                  # Docker image definition
├── .env.example                # Environment variables template
├── .gitignore                  # Git ignore rules
└── README.md                   # This file
```

## 🔧 Troubleshooting

### Common Issues

**Issue**: Connection refused
```bash
# Solution: Ensure server is running
uvicorn app.main:app --reload
```

**Issue**: OpenAI API errors
```bash
# Solution: Check API key in .env
echo $OPENAI_API_KEY
```

**Issue**: Database locked
```bash
# Solution: Delete and recreate database
rm voice_bot.db
# Restart server (will auto-create tables)
```

**Issue**: Slow response times
```bash
# Check:
# 1. OpenAI API status
# 2. Network latency
# 3. Enable streaming: STREAMING_ENABLED=True
```

## 🚢 Production Deployment

### Recommendations

1. **Use PostgreSQL** instead of SQLite
   ```env
   DATABASE_URL=postgresql+asyncpg://user:pass@host/dbname
   ```

2. **Enable HTTPS** for WebSocket security (wss://)

3. **Add Redis** for session management at scale

4. **Set up monitoring** (Prometheus + Grafana)

5. **Configure rate limiting** to prevent abuse

6. **Use process manager** (e.g., Gunicorn with Uvicorn workers)
   ```bash
   gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker
   ```

## 📝 License

This is a demo project for interview/educational purposes.

## 🙋 Support

For questions or issues:
1. Check the logs: `voice_bot.log`
2. Review configuration: `.env`
3. Test with simple scenarios first
4. Check OpenAI API status

## 🎯 Success Criteria

✅ Both bots handle conversation flows correctly  
✅ Response time consistently <800ms  
✅ Natural conversation feel (not robotic)  
✅ Accurate YES/NO detection (>95%)  
✅ Proper state management (no lost context)  
✅ Clean code with documentation  
✅ Working demo with test interface  
✅ Database logging functional  

---

**Built with ❤️ using FastAPI, OpenAI, and WebSocket**

