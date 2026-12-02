from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
from dotenv import load_dotenv
from models import Base, AgentRun, Step, Tool
import os
import requests
import time
import uuid
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load variables from backend/.env (gitignored) when present
load_dotenv()

# Database Connection - Use absolute path to avoid confusion
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'agent_control.db')}")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {})
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Agent Control Room API")

# Add CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dependency for database session
def get_db():
    db = Session(bind=engine)
    try:
        yield db
    finally:
        db.close()

# OpenRouter credentials — read from the environment, never hardcoded.
# Copy backend/.env.example to backend/.env and set OPENROUTER_API_KEY there.
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
MODEL = os.getenv("OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free")

# A run's input is stored verbatim and sent to the LLM, so cap it: an
# unbounded prompt can blow up the request and the stored row.
MAX_USER_INPUT_CHARS = 4000
# OpenRouter calls run in a background thread with no timeout before, so a
# hung provider would block that thread forever.
OPENROUTER_TIMEOUT_SECONDS = 60

@app.post("/runs")
def create_run(user_input: str, db: Session = Depends(get_db)):
    if not user_input or not user_input.strip():
        raise HTTPException(status_code=422, detail="user_input must not be empty")
    if len(user_input) > MAX_USER_INPUT_CHARS:
        raise HTTPException(
            status_code=422,
            detail=f"user_input must be at most {MAX_USER_INPUT_CHARS} characters",
        )
    run = AgentRun(user_input=user_input)
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"id": run.id, "status": "running"}

@app.get("/runs")
def list_runs(db: Session = Depends(get_db)):
    runs = db.query(AgentRun).order_by(AgentRun.created_at.desc()).all()
    return [
        {
            "id": run.id,
            "user_input": run.user_input,
            "final_output": run.final_output,
            "status": run.status,
            "total_cost": run.total_cost,
            "total_latency": run.total_latency,
            "created_at": run.created_at
        } for run in runs
    ]

@app.get("/runs/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)):
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    
    steps = db.query(Step).filter(Step.run_id == run_id).all()
    return {
        "id": run.id,
        "user_input": run.user_input,
        "final_output": run.final_output,
        "status": run.status,
        "total_cost": run.total_cost,
        "total_latency": run.total_latency,
        "created_at": run.created_at,
        "steps": [
            {
                "id": step.id,
                "step_type": step.step_type,
                "input": step.input,
                "output": step.output,
                "latency": step.latency,
                "cost": step.cost,
                "timestamp": step.timestamp
            } for step in steps
        ]
    }

@app.post("/runs/{run_id}/execute")
def execute_agent(run_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    background_tasks.add_task(run_agent_flow, run_id)
    return {"message": "Execution started"}

def run_agent_flow(run_id: str):
    db = Session(bind=engine)
    run = db.query(AgentRun).filter(AgentRun.id == run_id).first()
    if run is None:
        logger.error("run_agent_flow: run %s not found", run_id)
        db.close()
        return

    if not OPENROUTER_API_KEY:
        logger.error("OPENROUTER_API_KEY is not set; marking run %s as failed", run_id)
        run.status = "failure"
        run.final_output = "OPENROUTER_API_KEY is not set. Copy backend/.env.example to backend/.env and add your key."
        db.commit()
        db.close()
        return
    
    start_time = time.time()
    
    # 1. Simulate LLM Step
    llm_step_id = str(uuid.uuid4())
    step_start = time.time()
    
    try:
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": [{"role": "user", "content": run.user_input}],
            },
            timeout=OPENROUTER_TIMEOUT_SECONDS,
        )
        # A non-2xx response still parses as JSON (an error payload), so
        # check the status first — otherwise response_data['choices']
        # raises KeyError and the real provider error is lost.
        if response.status_code != 200:
            raise RuntimeError(
                f"OpenRouter returned HTTP {response.status_code}: {response.text[:500]}"
            )
        response_data = response.json()
        latency = (time.time() - step_start) * 1000
        
        output_content = response_data['choices'][0]['message']['content']
        tokens = response_data.get('usage', {}).get('total_tokens', 0)
        cost = tokens * 0.0000000  # "free" model
        
        llm_step = Step(
            id=llm_step_id,
            run_id=run_id,
            step_type="LLM",
            input={"prompt": run.user_input},
            output={"response": output_content, "tokens": tokens},
            latency=latency,
            cost=cost
        )
        db.add(llm_step)
        
        # 2. Update Run
        run.status = "success"
        run.final_output = output_content
        run.total_cost += cost
        run.total_latency += latency
        db.commit()
        
    except Exception as e:
        logger.exception("Agent run %s failed", run_id)
        run.status = "failure"
        # Record why the run failed so the UI shows the reason instead of
        # a bare "failure" with no explanation.
        run.final_output = f"Agent run failed: {e}"[:1000]
        db.commit()
    finally:
        db.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
