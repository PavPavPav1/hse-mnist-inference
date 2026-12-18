"""Open Inference Protocol HTTP/JSON, MNIST ONNX, no runtime downloads."""
import asyncio
import json
import math
import os
import re
from pathlib import Path

import numpy as np
import onnx
from feature_db import bias
from onnx.reference import ReferenceEvaluator

MODEL_NAME = os.getenv("MODEL_NAME", "mnist")
MODEL_PATH = Path(os.getenv("MODEL_PATH", str(Path(__file__).with_name("mnist-8.onnx"))))
VERSION = os.getenv("MODEL_VERSION", "1")
route = re.compile(r"/v2/models/" + re.escape(MODEL_NAME) + r"(?:/versions/" + re.escape(VERSION) + r")?(?:/(ready|infer))?")
engine = None
metadata = None
load_error = "model is loading"


def signature(name, tensor):
    dtype = tensor.type.tensor_type
    if dtype.elem_type != onnx.TensorProto.FLOAT:
        raise ValueError("expected FP32 model")
    return {"name": name, "datatype": "FP32", "shape": [d.dim_value for d in dtype.shape.dim]}


def load_model():
    global engine, metadata
    model = onnx.load(MODEL_PATH)
    onnx.checker.check_model(model)
    weights = {item.name for item in model.graph.initializer}
    source, = [item for item in model.graph.input if item.name not in weights]
    target, = model.graph.output
    candidate = ReferenceEvaluator(model)
    inputs = signature("image", source)
    outputs = signature("scores", target)
    candidate.run([target.name], {source.name: np.zeros(inputs["shape"], dtype=np.float32)})
    metadata = {"name": MODEL_NAME, "versions": [VERSION], "platform": "onnx_onnxv1",
                "inputs": [inputs], "outputs": [outputs]}
    engine = (candidate, source.name, target.name)


async def wait_for_model():
    global load_error
    while engine is None:
        try:
            await asyncio.to_thread(load_model)
        except Exception as exc:
            load_error = f"model loading failed: {type(exc).__name__}"
            print(load_error, flush=True)
            await asyncio.sleep(2)


def infer(body):
    if not isinstance(body, dict) or not isinstance(body.get("inputs"), list) or len(body["inputs"]) != 1:
        raise ValueError("expected one input tensor")
    if "id" in body and not isinstance(body["id"], str):
        raise ValueError("id must be a string")
    tensor = body["inputs"][0]
    input_spec, = metadata["inputs"]
    output_spec, = metadata["outputs"]
    if not isinstance(tensor, dict) or any(tensor.get(k) != v for k, v in input_spec.items()):
        raise ValueError("image must match model metadata")
    if any(type(dim) is not int for dim in tensor["shape"]):
        raise ValueError("shape requires integers")
    outputs = body.get("outputs", [{"name": "scores"}])
    if not isinstance(outputs, list) or len(outputs) > 1 or any(
            not isinstance(o, dict) or o.get("name") != "scores" for o in outputs):
        raise ValueError("unknown output")
    data = np.asarray(tensor.get("data"))
    shape = tuple(input_spec["shape"])
    if data.shape not in (shape, (math.prod(shape),)) or data.dtype.kind not in "iuf":
        raise ValueError("expected 784 numeric pixels in row-major order")
    with np.errstate(over="ignore", invalid="ignore"):
        image = data.astype(np.float32).reshape(shape)
        if not np.isfinite(image).all():
            raise ValueError("pixels must be finite FP32 values")
        parameters = body.get("parameters", {})
        if not isinstance(parameters, dict):
            raise ValueError("parameters must be an object")
        if "feature_key" in parameters:
            image = image + np.float32(bias(parameters["feature_key"]))
            if not np.isfinite(image).all():
                raise ValueError("feature produced nonfinite pixels")
        evaluator, source, target = engine
        scores, = evaluator.run([target], {source: image})
    if not np.isfinite(scores).all():
        raise ValueError("FP32 overflow during inference")
    result = {"model_name": MODEL_NAME, "model_version": VERSION, "outputs": [
        {**output_spec, "data": scores.flatten().tolist()} for _ in outputs]}
    if "id" in body:
        result["id"] = body["id"]
    return result


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        task = None
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                task = asyncio.create_task(wait_for_model())
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                if task:
                    task.cancel()
                await send({"type": "lifespan.shutdown.complete"})
                return
    if scope["type"] != "http":
        return
    path, method = scope["path"], scope["method"]
    match = route.fullmatch(path)
    status, result = 200, {}
    if method == "GET" and path == "/v2":
        result = {"name": "mnist-service", "version": VERSION, "extensions": []}
    elif method == "GET" and path == "/v2/health/live":
        result = {"live": True}
    elif method == "GET" and (path == "/v2/health/ready" or match and match[1] == "ready"):
        status = 200 if engine else 503
        result = {"name": MODEL_NAME, "ready": engine is not None} if match else {"live": engine is not None}
    elif match and (method == "GET" and match[1] is None or method == "POST" and match[1] == "infer"):
        if engine is None:
            status, result = 503, {"error": load_error}
        elif method == "GET":
            result = metadata
        else:
            raw = bytearray()
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                raw.extend(event.get("body", b""))
                if len(raw) > 1024 * 1024:
                    status, result = 413, {"error": "request exceeds 1 MiB"}
                    break
                if not event.get("more_body"):
                    try:
                        result = await asyncio.to_thread(infer, json.loads(raw))
                    except (ValueError, TypeError, OverflowError, RecursionError, UnicodeError) as exc:
                        status, result = 400, {"error": str(exc)}
                    except (OSError, RuntimeError, KeyError):
                        status, result = 503, {"error": "feature database unavailable"}
                    break
    else:
        status, result = 404, {"error": "unknown endpoint, model or version"}
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": json.dumps(result, allow_nan=False).encode()})
