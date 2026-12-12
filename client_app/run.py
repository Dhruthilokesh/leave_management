"""Run the client UI:  python run.py   (or: flask --app run run --port 5001)"""
import os

from dotenv import load_dotenv

load_dotenv()

from leave_client import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("CLIENT_HOST", "127.0.0.1"),
        port=int(os.environ.get("CLIENT_PORT", 5001)),
        debug=app.config.get("DEBUG", False),
    )
