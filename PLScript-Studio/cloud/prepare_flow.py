"""Stage a committed game revision, checking required native contracts before writing."""
from pathlib import Path
import io
import os
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[2]
if (root/"entry").is_dir(): root = root.parent


def prepare(destination, revision=None):
    revision = revision or os.environ.get("PLSCRIPT_REVISION","HEAD")
    archive = subprocess.check_output(
        ["git", "archive", "--format=zip", revision, "*.py", "_packs*"],
        cwd=root/"V1.0.0",
    )
    required = {
        "entry/effects.py": ["def printed_damage(", "_program_damage_part"],
        "models/observations.py": ["def effect_rule("],
        "pipeline/timings.py": ["def community_entry_triggers(", "def wait_headers("],
        "entry/pls/native.py": ["community=False"],
        "entry/interfaces.py": ["batch_size:", "event_source"],
        "entry/pls/binding.py": ["GROUP_ROOTS", "def signature(", "SELECT_SOURCE", "TARGET_SELECTION", "event_source", "@F-A"],
    }
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        missing=[path for path,markers in required.items()
                 if path not in z.namelist() or any(m not in z.read(path).decode("utf8") for m in markers)]
        if missing:
            raise SystemExit(f"版本 {revision} 缺少创作室需要的原生接口 {', '.join(missing)}。"
                             "未改动原发布物。工作树请用 build_contract.py --local 验证。")
        z.extractall(destination)


if __name__=="__main__":
    prepare(root/".plscript-release/flow-engine",sys.argv[1] if len(sys.argv)>1 else None)
