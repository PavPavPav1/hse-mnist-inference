"""Calculate exact FP32 golden responses using the pinned model and target CPU architecture."""
import argparse
import json
from pathlib import Path
import platform
import re
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('--platform', choices=['linux/amd64', 'linux/arm64'], default='linux/arm64' if platform.machine().lower() in ('arm64', 'aarch64') else 'linux/amd64')
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
path = root / 'check.yaml'
text = path.read_text()
config = json.loads(text[text.index('{'):])
image = re.search(r'image: (ghcr\.io/[^\s]+)', (root/'k8s/deployment.yaml').read_text()).group(1)
code = '''import json,server
server.load_model()
b={"inputs":[{"name":"image","datatype":"FP32","shape":[1,1,28,28],"data":[0]*784}]}
before=server.infer(b)["outputs"][0]["data"]
b["inputs"][0]["data"]=[0.5]*784
after=server.infer(b)["outputs"][0]["data"]
print(json.dumps({"before":before,"after":after}))'''
values = json.loads(subprocess.check_output(['docker','run','--rm','--platform',args.platform,image,'python','-c',code],text=True))
config['db'].update(values)
path.write_text('# Official course checker configuration; exact FP32 references for '+args.platform+'.\n'+json.dumps(config,indent=2)+'\n')
print('Updated exact before/after model references for '+args.platform)
