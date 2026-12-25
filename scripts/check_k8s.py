"""Integration checks against the current kubectl context; namespace is explicit."""
import argparse
import base64
import secrets
import urllib.request
import json
from pathlib import Path
import subprocess
import time

parser = argparse.ArgumentParser()
parser.add_argument("namespace")
parser.add_argument("--hpa", action="store_true")
args = parser.parse_args()
ns = args.namespace

def k(*cmd):
    return subprocess.check_output(["kubectl", "-n", ns, *cmd], text=True).strip()

def wait_ready():
    k("rollout", "status", "deployment/inference", "--timeout=300s")
    k("wait", "--for=condition=Ready", "pod", "-l", "app=inference", "--timeout=300s")

def remote(code):
    name = "client-" + str(time.time_ns())
    output = k("run", name, "--rm", "-i", "--restart=Never",
               "--image=ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v1", "--image-pull-policy=IfNotPresent",
               "--command", "--", "python", "-c", code)
    return output

client = """import json, urllib.request
base='http://inference:8080'
def request(path, body=None):
 r=urllib.request.Request(base+path, None if body is None else json.dumps(body).encode(), {'Content-Type':'application/json'})
 return json.load(urllib.request.urlopen(r,timeout=10))
"""
body = json.loads(Path("examples/inference.json").read_text())
wait_ready()
assert int(json.loads(k("get", "deployment", "inference", "-o", "json"))["status"]["readyReplicas"]) >= 2
print(remote(client + f"b={body!r}\nassert request('/v2/models/mnist/infer', b)['model_name']=='mnist'\nprint('DNS + inference OK')"))
# Each replica must actually execute inference against its mounted model.
pods = json.loads(k("get", "pods", "-l", "app=inference", "-o", "json"))["items"]
for pod in pods:
    code = client.replace("http://inference:8080", "http://127.0.0.1:8080") + f"b={body!r}\nassert request('/v2/models/mnist/infer',b)['model_name']=='mnist'"
    k("exec", pod["metadata"]["name"], "--", "python", "-c", code)
print("Inference on every replica OK")
forward = subprocess.Popen(["kubectl", "-n", ns, "port-forward", "service/inference", "18353:8080"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        try:
            with urllib.request.urlopen("http://127.0.0.1:18353/v2/models/mnist", timeout=2) as response:
                assert json.load(response)["name"] == "mnist"
            req = urllib.request.Request("http://127.0.0.1:18353/v2/models/mnist/infer", json.dumps(body).encode(), {"Content-Type":"application/json"})
            with urllib.request.urlopen(req, timeout=10) as response:
                assert json.load(response)["model_name"] == "mnist"
            print("Port-forward metadata + inference OK")
            break
        except OSError:
            time.sleep(1)
    else:
        raise AssertionError("port-forward failed")
finally:
    forward.terminate()
    forward.wait(timeout=10)

# Prove file reuse: record inode, size, mtime and content checksum from mounted PVC.
file_code = "import pathlib,hashlib,json; p=pathlib.Path('/models/mnist-8.onnx'); s=p.stat(); print(json.dumps([s.st_ino,s.st_size,s.st_mtime_ns,hashlib.sha256(p.read_bytes()).hexdigest()]))"
before = k("exec", "deployment/inference", "--", "python", "-c", file_code)
k("delete", "pod", "-l", "app=inference", "--wait=true")
wait_ready()
after = k("exec", "deployment/inference", "--", "python", "-c", file_code)
assert before == after, (before, after)
print("Pod recovery + persistent model without download OK")
k("patch", "configmap", "inference-config", "--type=merge", "-p", json.dumps({"data":{"MODEL_NAME":"renamed"}}))
k("rollout", "restart", "deployment/inference")
wait_ready()
print(remote(client + "assert request('/v2/models/renamed')['name']=='renamed'; print('ConfigMap rename OK')"))
k("patch", "configmap", "inference-config", "--type=merge", "-p", json.dumps({"data":{"MODEL_NAME":"mnist"}}))
k("rollout", "restart", "deployment/inference")
wait_ready()
k("set", "image", "deployment/inference", "inference=ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v2")
wait_ready()
print(remote(client + "assert request('/v2/models/mnist')['versions']==['2']; print('Update v2 OK')"))
k("rollout", "undo", "deployment/inference")
wait_ready()
print(remote(client + "assert request('/v2/models/mnist')['versions']==['1']; print('Rollback v1 OK')"))
# Temporary credentials are stored only in Secret, shared by DB and inference.
subprocess.run(["bash", "scripts/features.sh", ns], check=True)
# Simulate grader-supplied temporary credentials and restart both clients/server.
password = secrets.token_urlsafe(24)
k("patch", "secret", "inference-db", "--type=merge", "-p", json.dumps({"data":{"REDIS_PASSWORD":base64.b64encode(password.encode()).decode()}}))
k("rollout", "restart", "deployment/inference-features")
k("rollout", "status", "deployment/inference-features", "--timeout=180s")
k("rollout", "restart", "deployment/inference")
wait_ready()
feature_body = json.loads(Path("examples/inference-features.json").read_text())
probe = client + f"b={feature_body!r}\nprint(json.dumps(request('/v2/models/mnist/infer', b)['outputs']))"
def features(value):
    k("exec", "deployment/inference-features", "--", "sh", "-c", 'REDISCLI_AUTH="$REDIS_PASSWORD" redis-cli --user "$REDIS_USERNAME" SET mnist:demo:bias '+value)
features("0")
zero = remote(probe)
features("0.5")
changed = remote(probe)
# Compare only JSON output; kubectl appends pod deletion text.
assert zero.splitlines()[0] != changed.splitlines()[0], (zero, changed)
print("Redis feature change changes model scores OK")
features("0")
if args.hpa:
    load_code = client + f"""
import concurrent.futures, time
b={body!r}
end=time.monotonic()+180
def load(_):
 while time.monotonic()<end:
  try: request('/v2/models/mnist/infer',b)
  except Exception: pass
with concurrent.futures.ThreadPoolExecutor(12) as pool: list(pool.map(load,range(12)))
"""
    k("run", "inference-load", "--restart=Never", "--image=ghcr.io/pavpavpav1/hse-mnist-inference:hw2-v1",
      "--image-pull-policy=IfNotPresent", "--command", "--", "python", "-c", load_code)
    end=time.monotonic()+240
    while time.monotonic()<end:
        obj=json.loads(k("get","deployment","inference","-o","json"))
        if obj["spec"]["replicas"]==3 and obj["status"].get("readyReplicas",0)==3:
            print("HPA scale up to 3 OK")
            break
        time.sleep(5)
    else:
        raise AssertionError("HPA failed to scale to 3")
    k("delete", "pod", "inference-load", "--wait=true")
    end=time.monotonic()+360
    while time.monotonic()<end:
        obj=json.loads(k("get","deployment","inference","-o","json"))
        if obj["spec"]["replicas"]==2 and obj["status"].get("readyReplicas")==2:
            print("HPA scale down to 2 OK")
            break
        time.sleep(5)
    else:
        raise AssertionError("HPA failed to scale down to 2")
print("All Kubernetes checks passed")
