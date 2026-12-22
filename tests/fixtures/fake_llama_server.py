"""Stands in for llama-server in tests: serves /health and /v1/models on --port.
A model file whose name contains "crash" makes it exit at once; "oom" too, after saying what a full GPU says."""
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

args = sys.argv[1:]
opt = lambda k: args[args.index(k) + 1]
if "crash" in opt("-m"):
    sys.exit(3)
if "oom" in opt("-m"):
    sys.exit("ggml_backend_cuda_buffer_type_alloc_buffer: allocating 7000.00 MiB on device 0: cuda_malloc: out of memory")
time.sleep(0.5)  # a load delay, so readiness has to be waited for


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = {"/health": {"status": "ok"}, "/v1/models": {"data": [{"id": opt("--alias")}]}}.get(self.path)
        raw = json.dumps(body).encode()
        self.send_response(200 if body else 404)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *a):
        pass


HTTPServer(("127.0.0.1", int(opt("--port"))), H).serve_forever()
