"""Run the REST API:  python run.py   (or: flask --app run run --port 5000)"""
import os

from dotenv import load_dotenv

load_dotenv()

from leave_api import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("API_HOST", "127.0.0.1"),
        port=int(os.environ.get("API_PORT", 5000)),
        debug=app.config.get("DEBUG", False),
    )
