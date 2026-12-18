import asyncio
import copy
import json
import random
import unittest

import server

class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.load_model()
        cls.body = {"id": "test", "inputs": [{**server.metadata["inputs"][0], "data": [0.0] * 784}]}

    def test_valid_fuzz(self):
        rng = random.Random(42)
        for i in range(60):
            body = copy.deepcopy(self.body)
            body["inputs"][0]["data"] = [rng.uniform(-10, 10) for _ in range(784)]
            result = server.infer(body)
            self.assertEqual(result["id"], "test")
            self.assertEqual(len(result["outputs"][0]["data"]), 10)
            json.dumps(result, allow_nan=False)

    def test_invalid_tensors(self):
        for value in (None, {}, [], {"inputs": []}, {"inputs": [None]}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                server.infer(value)
        for field, value in [("shape", [1, 1, 29, 28]), ("shape", [True, 1, 28, 28]),
                             ("datatype", "FP64"), ("name", "x"), ("data", []),
                             ("data", [True]*784), ("data", ["1"]*784),
                             ("data", [float("nan")]*784), ("data", [1e300]*784)]:
            body = copy.deepcopy(self.body)
            body["inputs"][0][field] = value
            with self.subTest(field=field, value=str(value)[:50]), self.assertRaises(ValueError):
                server.infer(body)
        for field, value in [("id", 1), ("outputs", [{"name":"bad"}]), ("parameters", [])]:
            body = copy.deepcopy(self.body)
            body[field] = value
            with self.assertRaises(ValueError):
                server.infer(body)

    def test_output_selection(self):
        body = copy.deepcopy(self.body)
        body["outputs"] = []
        self.assertEqual(server.infer(body)["outputs"], [])

    def test_ready_and_errors(self):
        async def call(path, method="GET", raw=b""):
            messages = []
            async def receive():
                return {"type":"http.request", "body":raw}
            async def send(message):
                messages.append(message)
            await server.app({"type":"http", "path":path, "method":method}, receive, send)
            return messages[0]["status"], json.loads(messages[1]["body"])
        previous = server.engine
        try:
            server.engine = None
            self.assertEqual(asyncio.run(call("/v2/health/live"))[0], 200)
            self.assertEqual(asyncio.run(call("/v2/health/ready"))[0], 503)
            self.assertEqual(asyncio.run(call("/v2/models/"+server.MODEL_NAME))[0], 503)
        finally:
            server.engine = previous
        self.assertEqual(asyncio.run(call("/v2/health/ready"))[0], 200)
        self.assertEqual(asyncio.run(call("/v2/models/unknown"))[0], 404)
        path = "/v2/models/" + server.MODEL_NAME + "/infer"
        self.assertEqual(asyncio.run(call(path, "POST", b"{broken"))[0], 400)
        self.assertEqual(asyncio.run(call(path, "POST", b"x"*1048577))[0], 413)

if __name__ == "__main__":
    unittest.main()
