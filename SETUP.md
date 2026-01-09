# 🚀 Quick Setup Guide

## Prerequisites

- Python 3.11 or higher
- OpenAI API key ([Get one here](https://platform.openai.com/api-keys))
- Terminal/Command prompt

## Step-by-Step Setup

### 1. Install Python Dependencies

```bash
# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure OpenAI API Key

**IMPORTANT**: You must set your OpenAI API key for the bots to work!

Edit the `.env` file:
```bash
nano .env  # or use any text editor
```

Find this line and replace with your actual key:
```env
OPENAI_API_KEY=your_openai_api_key_here
```

Change to:
```env
OPENAI_API_KEY=sk-proj-xxxxxxxxxxxxxxxxxxxxx
```

### 3. Start the Server

**Option A: Using the startup script (Linux/Mac)**
```bash
chmod +x start.sh
./start.sh
```

**Option B: Manual start**
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Open the Test Interface

Open your browser and navigate to:
```
http://localhost:8000
```

## 🎯 Quick Test

1. **Click "Connect"** button
2. **Select a bot** (Lead Qualifier or Loan Eligibility)
3. **Start chatting** - The bot will ask you questions
4. **Answer with**: Yes, No, Haan (Hindi: Yes), Nahi (Hindi: No)
5. **Watch the stats** panel for response times

## 📊 Demo Scenarios

### Scenario 1: Hot Lead (All Yes)
```
Bot: Do you own your home?
You: Yes

Bot: Is your budget over $10,000?
You: Yes

Bot: Are you looking to start within 3 months?
You: Yes

✅ Result: HOT_LEAD
```

### Scenario 2: Disqualified (Any No)
```
Bot: Do you own your home?
You: No

❌ Result: DISQUALIFIED
```

### Scenario 3: Hinglish Support
```
Bot: Are you a salaried employee?
You: Haan (Yes in Hindi)

Bot: Is your monthly salary above ₹25,000?
You: Bilkul (Absolutely in Hindi)

Bot: Do you reside in a metro city?
You: Nahi (No in Hindi)

❌ Result: INELIGIBLE
```

## 🔍 Viewing Results

### Check Session Details
```bash
# Get all sessions
curl http://localhost:8000/stats

# Get specific session
curl http://localhost:8000/sessions/{session_id}

# Get session performance stats
curl http://localhost:8000/sessions/{session_id}/stats
```

### View Database
```bash
# Install SQLite browser (optional)
sqlite3 voice_bot.db

# View sessions
sqlite> SELECT * FROM call_sessions;

# View conversations
sqlite> SELECT * FROM conversation_turns ORDER BY timestamp DESC LIMIT 10;

# View lead qualifications
sqlite> SELECT * FROM lead_qualifications;
```

## 🧪 Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage report
pytest tests/ --cov=app --cov-report=html

# View coverage report
open htmlcov/index.html  # On Mac
xdg-open htmlcov/index.html  # On Linux
```

## 📝 API Documentation

Once the server is running, visit:
```
http://localhost:8000/docs
```

This shows interactive API documentation (Swagger UI).

## ⚡ Performance Targets

The system is optimized for:
- ✅ **Response Time**: < 800ms (average)
- ✅ **WebSocket Latency**: < 100ms
- ✅ **YES/NO Detection**: > 95% accuracy
- ✅ **Uptime**: 99.9% for long-running sessions

Watch the stats panel in the UI to see real-time performance metrics!

## 🐛 Troubleshooting

### Issue: "Connection refused"
**Solution**: Make sure the server is running
```bash
uvicorn app.main:app --reload
```

### Issue: "OpenAI API error"
**Solution**: Check your API key in .env file
```bash
cat .env | grep OPENAI_API_KEY
```

### Issue: "Module not found"
**Solution**: Install dependencies
```bash
pip install -r requirements.txt
```

### Issue: "Database is locked"
**Solution**: Close other connections or delete and recreate
```bash
rm voice_bot.db
# Restart server - it will recreate tables automatically
```

## 🐳 Docker Alternative

If you prefer Docker:
```bash
# Build and run
docker-compose up --build

# Access at http://localhost:8000
```

## 🎓 Learning Resources

- **FastAPI Docs**: https://fastapi.tiangolo.com/
- **WebSocket Guide**: https://developer.mozilla.org/en-US/docs/Web/API/WebSocket
- **OpenAI API**: https://platform.openai.com/docs
- **SQLAlchemy**: https://docs.sqlalchemy.org/

## 📞 Support

Check the logs for debugging:
```bash
tail -f voice_bot.log
```

Or view in real-time while running:
```bash
LOG_LEVEL=DEBUG uvicorn app.main:app --reload
```

---

**Ready to go! 🚀**

Your Voice AI Bot is now running. Open http://localhost:8000 and start testing!

