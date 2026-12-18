"""CVM files: the daily quotas (two formats, before and after CVM Resolution 175) and the FIDC monthly report."""

import io
import zipfile
from datetime import date

import requests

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


FIDC_QUOTAS = (
    "TP_FUNDO_CLASSE;CNPJ_FUNDO_CLASSE;DENOM_SOCIAL;DT_COMPTC;TAB_X_CLASSE_SERIE;TAB_X_QT_COTA;TAB_X_VL_COTA\n"
    "Classe;22.222.222/0001-22;FIDC A;2025-05-31;Subclasse Senior Série 1;608679357.03;1.80\n"
    "Classe;22.222.222/0001-22;FIDC A;2025-05-31;Subclasse Subordinada 1;0.00;0.00\n"
    "Classe;33.333.333/0001-33;OTHER;2025-05-31;Subclasse Senior Série 1;10.00;1.00\n"
)
FIDC_RETURNS = (
    "TP_FUNDO_CLASSE;CNPJ_FUNDO_CLASSE;DENOM_SOCIAL;DT_COMPTC;TAB_X_CLASSE_SERIE;TAB_X_VL_RENTAB_MES\n"
    "Classe;22.222.222/0001-22;FIDC A;2025-05-31;Subclasse Senior Série 1;1.29\n"
    "Classe;22.222.222/0001-22;FIDC A;2025-05-31;Subclasse Subordinada 1;0.00\n"
    "Classe;33.333.333/0001-33;OTHER;2025-05-31;Subclasse Senior Série 1;9.99\n"
)


def test_reads_the_fidc_monthly_report_of_each_subclass(tmp_path, monkeypatch):
    monkeypatch.setattr(public_data, "CACHE", tmp_path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("inf_mensal_fidc_tab_X_2_202505.csv", FIDC_QUOTAS.encode("latin-1"))
        archive.writestr("inf_mensal_fidc_tab_X_3_202505.csv", FIDC_RETURNS.encode("latin-1"))
    (tmp_path / "cvm").mkdir()
    (tmp_path / "cvm" / "inf_mensal_fidc_202505.zip").write_bytes(buffer.getvalue())
    reports = public_data.cvm_fidc_month({"22.222.222/0001-22"}, "202505")
    assert reports == {
        "22.222.222/0001-22": {
            "date": "2025-05-31",
            "subclasses": [
                {"name": "Subclasse Senior Série 1", "quotas": 608679357.03, "return_pct": 1.29},
                {"name": "Subclasse Subordinada 1", "quotas": 0.0, "return_pct": 0.0},
            ],
        }
    }


def test_a_fidc_report_not_published_yet_is_no_report(tmp_path, monkeypatch):
    monkeypatch.setattr(public_data, "CACHE", tmp_path)
    response = requests.Response()
    response.status_code = 404

    def not_found(url, timeout=120):
        raise requests.HTTPError(response=response)

    monkeypatch.setattr(public_data, "_download", not_found)
    assert public_data.cvm_fidc_month({"22.222.222/0001-22"}, "202505") == {}
