"""CVM daily quota files changed format with CVM Resolution 175: both must be read."""

import io
import zipfile
from datetime import date

from src.market import public_data

OLD = (
    "TP_FUNDO;CNPJ_FUNDO;DT_COMPTC;VL_TOTAL;VL_QUOTA;VL_PATRIM_LIQ;CAPTC_DIA;RESG_DIA;NR_COTST\n"
    "FI;11.111.111/0001-11;2023-11-09;1;1.50;1;0;0;1\n"
)
NEW = (
    "TP_FUNDO_CLASSE;CNPJ_FUNDO_CLASSE;ID_SUBCLASSE;DT_COMPTC;VL_TOTAL;VL_QUOTA;VL_PATRIM_LIQ;CAPTC_DIA;RESG_DIA;NR_COTST\n"
    "CLASSES - FIF;11.111.111/0001-11;;2025-04-07;1;2.00;1;0;0;1\n"
    "CLASSES - FIF;11.111.111/0001-11;SUB1;2025-04-07;1;9.99;1;0;0;1\n"
)


def write_zip(folder, month, text):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"inf_diario_fi_{month}.csv", text.encode("latin-1"))
    (folder / "cvm").mkdir(exist_ok=True)
    (folder / "cvm" / f"inf_diario_fi_{month}.zip").write_bytes(buffer.getvalue())


def test_reads_old_and_new_cvm_formats(tmp_path, monkeypatch):
    monkeypatch.setattr(public_data, "CACHE", tmp_path)
    write_zip(tmp_path, "202311", OLD)
    write_zip(tmp_path, "202504", NEW)
    quotas = public_data.cvm_quotas({"11.111.111/0001-11"}, {"202311", "202504"})
    # The sub-class row (9.99) is ignored: the class quota is the one used.
    assert quotas == {"11.111.111/0001-11": {date(2023, 11, 9): 1.50, date(2025, 4, 7): 2.00}}
