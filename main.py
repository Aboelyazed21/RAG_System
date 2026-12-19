"""Start the web app: python main.py  ->  http://127.0.0.1:8000"""
import threading
import webbrowser

import uvicorn

import csc4103  # loads .env
from web.server import app

if __name__ == "__main__":
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
    uvicorn.run(app, host="127.0.0.1", port=8000)
