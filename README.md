# Job Email Tracker

React dashboard + FastAPI backend. Reads Gmail over IMAP, classifies job emails with free Gemini, stores results in Supabase (schema `gmail_tracker`).

## Setup
1. Gmail: enable 2-Step Verification, then create an App Password.
2. Copy `.env.example` to `.env` (in this folder) and fill it in.
3. Backend:
   ```
   cd backend
   python -m venv .venv; .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn main:app --reload
   ```
4. Frontend (new terminal):
   ```
   cd frontend
   npm install
   npm run dev
   ```
   Open http://localhost:5173

Each email is analysed once. The first sync covers the last 28 days; later syncs only process new mail. Stored data is never deleted.
