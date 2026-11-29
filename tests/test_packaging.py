import zipfile
import pytest
from scripts.package import content_issues, scan_package


def test_content_scan_and_archive_paths(tmp_path):
    assert content_issues('doc.txt', b'MZ invalid non-PE text')
    assert content_issues('doc.txt', b'A' * 2100)
    assert content_issues('doc.txt', bytes([208, 207, 17, 224, 161, 177, 26, 225]))
    assert content_issues('.env', b'PELAB_MODE=demo')
    path = tmp_path / 'safe.zip'
    with zipfile.ZipFile(path, 'w') as f:
        f.writestr('README.md', 'Tài liệu phần mềm, không có mẫu PE.')
    assert scan_package(path)['status'] == 'passed'
    with zipfile.ZipFile(path, 'w') as f:
        f.writestr('../outside.txt', 'text')
    with pytest.raises(ValueError):
        scan_package(path)


def test_archive_manifest_checksum_duplicate_and_drive_paths(tmp_path):
    import hashlib
    import json
    path = tmp_path / "manifest.zip"
    content = b"Software documentation only."
    manifest = {"files": [{"path": "README.md", "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}]}
    def write(entries):
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in entries:
                archive.writestr(name, data)
    write([("README.md", content), ("package-manifest.json", json.dumps(manifest))])
    result = scan_package(path, require_manifest=True)
    assert result["manifest_verified"] and result["package_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    for entries in (
        [("README.md", b"tampered"), ("package-manifest.json", json.dumps(manifest))],
        [("README.md", content), ("readme.md", content)],
        [("C:escape.txt", content)],
    ):
        write(entries)
        with pytest.raises(ValueError):
            scan_package(path, require_manifest=True)
