"""Kiểm tra metadata/checksum bằng archive chỉ chứa văn bản, không có thư viện native/PE."""
import json
import zipfile
import pytest
from scripts import wheelhouse
from scripts.evidence import sha256


def test_wheelhouse_checks_platform_locks_checksum_and_extra_files(tmp_path, monkeypatch):
    info = {"version": [3, 11, 9], "bits": 64, "platform": "win-amd64"}
    wheel = tmp_path / "software_metadata_only-1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("software_metadata_only-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: software-metadata-only\nVersion: 1.0\n")
    meta = wheelhouse.wheel_info(wheel)
    manifest = {"format_version": 1, "platform": wheelhouse.platform_id(info),
                "locks": {p.name: sha256(p) for p in wheelhouse.ROOT.glob("requirements-*.lock")},
                "wheels": [{"file": wheel.name, "sha256": sha256(wheel), "distribution": meta}]}
    file = tmp_path / "wheelhouse-manifest.json"
    def save(value):
        file.write_text(json.dumps(value), encoding="utf-8")
    monkeypatch.setattr(wheelhouse, "required_pins", lambda _: {"software-metadata-only": "1.0"})
    save(manifest)
    assert wheelhouse.verify(tmp_path, "web", info)[1]["software-metadata-only"]
    for patch in ({"locks": {}}, {"platform": {**manifest["platform"], "python": "3.14"}},
                  {"wheels": [{**manifest["wheels"][0], "sha256": "0" * 64}]}):
        save({**manifest, **patch})
        with pytest.raises(ValueError):
            wheelhouse.verify(tmp_path, "web", info)
    save(manifest)
    (tmp_path / "personal-cache.txt").write_text("not a dependency", encoding="utf-8")
    with pytest.raises(ValueError, match="ngoài danh sách"):
        wheelhouse.verify(tmp_path, "web", info)
