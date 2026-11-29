"""KServe V2 HTTP endpoint for the ONNX Model Zoo digit classifier."""
import json
import re
from pathlib import Path

import numpy as np
import onnx
from onnx.reference import ReferenceEvaluator

model = onnx.load(Path(__file__).with_name("mnist-8.onnx"))
onnx.checker.check_model(model)
engine = ReferenceEvaluator(model)
weights = {item.name for item in model.graph.initializer}
source, = [item for item in model.graph.input if item.name not in weights]
target, = model.graph.output


def signature(name, tensor):
    dtype = tensor.type.tensor_type
    assert dtype.elem_type == onnx.TensorProto.FLOAT
    return {"name": name, "datatype": "FP32",
            "shape": [d.dim_value for d in dtype.shape.dim]}


input_spec = signature("image", source)
output_spec = signature("scores", target)
metadata = {"name": "mnist", "versions": ["1"], "platform": "onnx_onnxv1",
            "inputs": [input_spec], "outputs": [output_spec]}
route = re.compile(r"/v2/models/mnist(?:/versions/1)?(?:/(ready|infer))?")


def infer(body):
    if not isinstance(body, dict) or not isinstance(body.get("inputs"), list) or len(body["inputs"]) != 1:
        raise ValueError("expected one input tensor")
    tensor = body["inputs"][0]
    if not isinstance(tensor, dict) or any(tensor.get(k) != v for k, v in input_spec.items()):
        raise ValueError("image must match model metadata")
    if any(type(dim) is not int for dim in tensor["shape"]):
        raise ValueError("shape requires integers")
    outputs = body.get("outputs", [output_spec])
    if not isinstance(outputs, list) or len(outputs) > 1 or any(
            not isinstance(o, dict) or o.get("name") != "scores" for o in outputs):
        raise ValueError("unknown output")
    data = np.asarray(tensor.get("data"))
    shape = tuple(input_spec["shape"])
    if data.shape not in (shape, (int(np.prod(shape)),)) or data.dtype.kind not in "iuf":
        raise ValueError("expected 784 numeric pixels in row-major order")
    with np.errstate(over="ignore", invalid="ignore"):
        image = data.astype(np.float32).reshape(shape)
        if not np.isfinite(image).all():
            raise ValueError("pixels must be finite FP32 values")
        scores, = engine.run([target.name], {source.name: image})
    if not np.isfinite(scores).all():
        raise ValueError("FP32 overflow during inference")
    result = {"model_name": "mnist", "model_version": "1", "outputs": [
        {**output_spec, "data": scores.flatten().tolist()} for _ in outputs]}
    if "id" in body:
        if not isinstance(body["id"], str):
            raise ValueError("id must be a string")
        result["id"] = body["id"]
    return result


async def app(scope, receive, send):
    if scope["type"] != "http":
        raise NotImplementedError
    path = scope["path"]
    match = route.fullmatch(path)
    method = scope["method"]
    status, result = 200, {}
    if method == "GET" and path == "/v2":
        result = {"name": "mnist-service", "version": "1", "extensions": []}
    elif method == "GET" and path in ("/v2/health/live", "/v2/health/ready"):
        pass
    elif match and method == "GET" and match[1] in (None, "ready"):
        result = {} if match[1] else metadata
    elif match and method == "POST" and match[1] == "infer":
        raw = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            raw.extend(event["body"])
            if len(raw) > 1024 * 1024:
                status, result = 413, {"error": "request exceeds 1 MiB"}
                break
            if not event.get("more_body"):
                try:
                    result = infer(json.loads(raw))
                except (ValueError, TypeError, OverflowError, RecursionError) as exc:
                    status, result = 400, {"error": str(exc)}
                break
    else:
        status, result = 404, {"error": "unknown endpoint, model or version"}
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": json.dumps(result).encode()})
