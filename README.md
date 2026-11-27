# To-Do Application

React + TypeScript frontend and FastAPI backend for the Group 12 To-Do Application.

## Run locally

1. In `backend/`, create and activate a virtual environment, then install the backend dependencies:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Configure `backend/.env` with the existing database URL and JWT secret. Set `GEMINI_API_KEY` there; optionally set `GEMINI_MODEL`. Keep this key in the backend only. Do not replace an existing `.env` file.

3. Start the API from `backend/`:

   ```powershell
   uvicorn app.main:app --reload
   ```

4. In a separate terminal, install the locked frontend dependencies and start Vite:

   ```powershell
   cd frontend
   npm ci
   npm run dev
   ```

   Open `http://localhost:5173`, sign in, and use **AI Task Intelligence** on the dashboard. The development server proxies API requests to FastAPI on port 8000.

## AI Task Intelligence

`POST /api/ai/deadline-risk` requires the existing bearer-token authentication. It analyzes only the signed-in user's pending and in-progress tasks, uses the server-side Gemini configuration, and returns validated risk assessments, an ordered recovery plan, recommendations, and a next action. It does not update task records. Empty open-task lists return an empty analysis without an AI call.

Run the backend regression tests from `backend/`:

```powershell
python -m unittest discover -s tests
```
