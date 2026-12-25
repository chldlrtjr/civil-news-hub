"""build_data_bundle.py 가 실제로 만드는 번들이 Vercel 빌드 검사(check_data_bundle.js)를 통과하는지"""
import os
import shutil
import subprocess

import pytest

import build_data_bundle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_builder_output_passes_check(tmp_path, monkeypatch):
    out = tmp_path / "cnh_data_bundle.js"
    monkeypatch.setattr(build_data_bundle, "OUTPUT_BUNDLE_PATH", str(out))
    build_data_bundle.build_bundle()
    r = subprocess.run(["node", os.path.join(ROOT, "check_data_bundle.js"), str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    out.write_text(out.read_text(encoding="utf-8") + "alert(1)\n", encoding="utf-8")
    r = subprocess.run(["node", os.path.join(ROOT, "check_data_bundle.js"), str(out)], capture_output=True, text=True)
    assert r.returncode != 0


def test_broken_json_keeps_the_old_bundle(tmp_path, monkeypatch):
    # 자료 파일이 쓰다 끊긴 채면 그 칸을 비운 번들을 올렸어요 → 멈추고 예전 번들을 둠
    data, out = tmp_path / "data", tmp_path / "cnh_data_bundle.js"
    shutil.copytree(os.path.join(ROOT, "data"), data, ignore=lambda d, names: [n for n in names if not n.endswith(".json")])
    (data / "jobs.json").write_text('{"jobs": [{"id": "a"', encoding="utf-8")
    out.write_text("예전 번들", encoding="utf-8")
    monkeypatch.setattr(build_data_bundle, "DATA_DIR", str(data))
    monkeypatch.setattr(build_data_bundle, "OUTPUT_BUNDLE_PATH", str(out))
    with pytest.raises(SystemExit) as e:
        build_data_bundle.build_bundle()
    assert e.value.code not in (0, None)
    assert out.read_text(encoding="utf-8") == "예전 번들"


def test_half_written_bundle_never_replaces_the_old_one(tmp_path, monkeypatch):
    # 디스크가 가득 차 쓰다 말면 반쪽 번들이 그대로 올라가 사이트가 비었어요
    out = tmp_path / "cnh_data_bundle.js"
    out.write_text("예전 번들", encoding="utf-8")
    monkeypatch.setattr(build_data_bundle, "OUTPUT_BUNDLE_PATH", str(out))
    real_open = open

    def full_disk(path, mode="r", *a, **k):
        f = real_open(path, mode, *a, **k)
        if "w" in mode:
            write = f.write

            def half(s):
                write(s[:100])
                raise OSError(28, "No space left on device")
            f.write = half
        return f
    monkeypatch.setattr("builtins.open", full_disk)
    with pytest.raises(OSError):
        build_data_bundle.build_bundle()
    monkeypatch.undo()
    assert out.read_text(encoding="utf-8") == "예전 번들"
