"""Exercise both inference routes using the tensors advertised by the service."""
import argparse
import concurrent.futures
import json
import math
import time
import urllib.error
import urllib.request

parser = argparse.ArgumentParser()
parser.add_argument("url")
parser.add_argument("--model", default="mnist")
parser.add_argument("--requests", type=int, default=32)
parser.add_argument("--clients", type=int, default=4)
args = parser.parse_args()


def request(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(args.url + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.load(response)


base = "/v2/models/" + args.model
meta = request(base)
version = meta["versions"][0]
for path in ("/v2", "/v2/health/live", "/v2/health/ready", base + "/ready",
             base + "/versions/" + version + "/ready"):
    request(path)
meta = request(base)
assert meta == request(base + "/versions/" + version + "")
spec, = meta["inputs"]
out, = meta["outputs"]
pixels = math.prod(spec["shape"])


def run(i):
    row = [((j + i) % 256) / 255 for j in range(pixels)]
    start = time.perf_counter()
    reply = request(base + "/infer", {"id": str(i), "inputs": [{**spec, "data": row}]})
    elapsed = time.perf_counter() - start
    assert reply["id"] == str(i)
    tensor, = reply["outputs"]
    assert all(tensor[k] == v for k, v in out.items())
    assert len(tensor["data"]) == math.prod(out["shape"]) and all(map(math.isfinite, tensor["data"]))
    return elapsed


sample = [0.0] * pixels
def predict(data):
    return request(base + "/versions/" + version + "/infer", {"inputs": [{**spec, "data": data}]})["outputs"]


assert predict(sample) == predict([[[sample[i:i+28] for i in range(0, pixels, 28)]]])
assert predict(sample) != predict([1.0] * pixels)
try:
    predict([])
except urllib.error.HTTPError as error:
    assert error.code == 400 and "error" in json.load(error)
else:
    raise AssertionError("invalid shape accepted")
for i in range(8):
    run(i)
start = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(args.clients) as pool:
    times = sorted(pool.map(run, range(args.requests)))
duration = time.perf_counter() - start
print(f"{len(times)} successful requests, {args.clients} clients, {duration:.2f} s, "
      f"{len(times)/duration:.1f} req/s")
for p in (50, 95, 99):
    print(f"p{p}: {times[math.ceil(len(times)*p/100)-1]*1000:.2f} ms")
