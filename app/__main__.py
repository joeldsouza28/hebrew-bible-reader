import argparse

import uvicorn

p = argparse.ArgumentParser(description="Hebrew Bible reader")
p.add_argument("--host", default="127.0.0.1")
p.add_argument("--port", type=int, default=8100)
a = p.parse_args()
uvicorn.run("app.main:app", host=a.host, port=a.port)
