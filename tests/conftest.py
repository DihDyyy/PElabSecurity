import pytest
from backend.pelab.schema import COMMIT
from backend.pelab.util import digest


@pytest.fixture
def tiny_schema():
    # Chỉ hợp đồng kiểm thử 10 chiều trong RAM; không phải schema nghiên cứu.
    content = {"schema_id": "software_contract_only", "commit": COMMIT, "dimension": 10,
               "feature_names": [f"software_test_{i}" for i in range(10)],
               "groups": [{"id": f"g{i}", "label": f"G{i}", "start": i * 2, "end_exclusive": i * 2 + 2} for i in range(5)]}
    return {**content, "schema_hash": digest(content)}
