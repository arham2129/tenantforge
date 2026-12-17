from pathlib import Path
import uvicorn
from fastapi.staticfiles import StaticFiles
from main import app

if __name__ == "__main__":
    dist = Path(__file__).parent / "dist"
    if not (dist / "index.html").exists():
        raise SystemExit("Run npm ci and npm run build first.")
    app.mount("/", StaticFiles(directory=dist, html=True))
    uvicorn.run(app, host="127.0.0.1", port=8000)
