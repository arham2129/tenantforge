from pathlib import Path
import uvicorn, os
from fastapi.staticfiles import StaticFiles
from app.main import app

if __name__ == "__main__":
    dist = Path(__file__).resolve().parents[1] / "dist"
    if not (dist / "index.html").exists():
        raise SystemExit("Run npm ci and npm run build first.")
    app.mount("/", StaticFiles(directory=dist, html=True))
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("TF_PORT", "8000")))
