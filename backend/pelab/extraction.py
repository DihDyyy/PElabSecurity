import hashlib
import math
import struct
from collections import Counter
from .errors import LabError


def validate_pe(bytez):
    if not bytez.startswith(b"MZ"):
        raise LabError("INVALID_PE", "Tệp không có DOS signature MZ hợp lệ.", 422)
    if len(bytez) < 64:
        raise LabError("INVALID_PE", "DOS Header bị cắt cụt.", 422)
    offset = struct.unpack_from("<I", bytez, 60)[0]
    if offset < 64 or offset + 24 > len(bytez) or bytez[offset:offset + 4] != b"PE\x00\x00":
        raise LabError("INVALID_PE", "Offset hoặc chữ ký PE/COFF không hợp lệ.", 422)
    pe = None
    try:
        import pefile
        pe = pefile.PE(data=bytez, fast_load=False)
        sections = pe.FILE_HEADER.NumberOfSections
        table_end = offset + 24 + pe.FILE_HEADER.SizeOfOptionalHeader + sections * 40
        if not 1 <= sections <= 96 or len(pe.sections) != sections or table_end > len(bytez):
            raise ValueError("Section table không đầy đủ.")
        if pe.OPTIONAL_HEADER.Magic not in (0x10B, 0x20B) or pe.OPTIONAL_HEADER.SizeOfHeaders > len(bytez):
            raise ValueError("Optional Header không hợp lệ.")
        for s in pe.sections:
            if s.SizeOfRawData and (s.PointerToRawData < table_end or s.PointerToRawData + s.SizeOfRawData > len(bytez)):
                raise ValueError("Section raw data nằm ngoài tệp.")
        return pe
    except ImportError as exc:
        raise LabError("EXTRACTOR_NOT_READY", "Chưa cài pefile theo dependency lock.", 503) from exc
    except Exception as exc:
        if pe is not None:
            pe.close()
        raise LabError("INVALID_PE", "Parser từ chối PE bị hỏng hoặc bị cắt cụt.", 422) from exc


def vectorize_raw(raw, schema):
    import numpy as np
    from .schema import official_module
    module = official_module()
    vectors = []
    try:
        for b in schema["blocks"]:
            if b["raw_key"] not in raw:
                raise ValueError("Thiếu raw block " + b["raw_key"])
            vector = np.asarray(getattr(module, b["class"])().process_raw_features(raw[b["raw_key"]]), dtype=np.float32)
            if vector.shape != (b["dimension"],) or not np.isfinite(vector).all():
                raise ValueError("Shape hoặc số không hữu hạn.")
            vectors.append(vector)
        return np.concatenate(vectors).astype(np.float32)
    except Exception as exc:
        raise LabError("EXTRACTION_FAILED", "Không vector hóa được raw features theo schema đã chốt.", 422) from exc


def extract(bytez, schema, parsed_pe=None):
    from .schema import official_module
    pe = parsed_pe if parsed_pe is not None else validate_pe(bytez)
    try:
        module = official_module()
        raw = {b["raw_key"]: getattr(module, b["class"])().raw_features(bytez, pe) for b in schema["blocks"]}
        vector = vectorize_raw(raw, schema)
        counts = Counter(bytez)
        entropy = -sum((c / len(bytez)) * math.log2(c / len(bytez)) for c in counts.values())
        metadata = {
            "sha256": hashlib.sha256(bytez).hexdigest(), "size": len(bytez),
            "architecture": "PE32+" if pe.OPTIONAL_HEADER.Magic == 0x20B else "PE32",
            "pe_type": "DLL" if pe.is_dll() else "EXE", "machine": hex(pe.FILE_HEADER.Machine),
            "parser_status": "valid_with_warnings" if pe.get_warnings() else "valid",
            "parser_warnings": [str(x)[:300] for x in pe.get_warnings()[:20]],
            "header": raw["header"],
            "imports": {str(k)[:160]: [str(v)[:160] for v in values[:100]] for k, values in list(raw["imports"].items())[:100]},
            "sections": raw["section"], "strings": raw["strings"],
            "byte_statistics": {"entropy_bits": entropy, "histogram": raw["histogram"], "byteentropy": raw["byteentropy"]},
            "feature_count": len(vector), "strings_content_stored": False,
        }
        return vector, metadata, raw
    except LabError:
        raise
    except Exception as exc:
        raise LabError("EXTRACTION_FAILED", "Trích xuất thất bại; không thay bằng vector 0.", 422) from exc
    finally:
        pe.close()
