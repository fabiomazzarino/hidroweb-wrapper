# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Packaging, public exports, and constants integrity tests."""

import hidroweb_wrapper
from hidroweb_wrapper import HidroWebConsts as hwc, HidroWebWrapper, __version__


def test_public_exports():
    """Ensures public package symbols and version metadata are exposed."""
    assert isinstance(__version__, str)
    assert len(__version__) > 0
    assert hidroweb_wrapper.HidroWebWrapper is HidroWebWrapper
    assert hidroweb_wrapper.HidroWebConsts is hwc
    assert set(hidroweb_wrapper.__all__) == {"HidroWebWrapper", "HidroWebConsts", "__version__"}


def test_base_url_and_endpoints_format():
    """Validates that URL_BASE and all 21 SERVICE_* constants follow expected path conventions."""
    assert hwc.URL_BASE == "https://www.ana.gov.br/hidrowebservice"
    assert not hwc.URL_BASE.endswith("/")

    service_attrs = [attr for attr in dir(hwc) if attr.startswith("SERVICE_")]
    assert len(service_attrs) == 22  # All 22 SERVICE_* endpoints in HidroWebConsts

    endpoints = [getattr(hwc, attr) for attr in service_attrs]
    # All endpoint paths must be unique and start with /EstacoesTelemetricas/
    assert len(endpoints) == len(set(endpoints))
    for path in endpoints:
        assert path.startswith("/EstacoesTelemetricas/")
        assert path.endswith("/v1")


def test_all_21_swagger_services_exist_on_wrapper():
    """Verifies that HidroWebWrapper exposes methods for every endpoint in the Swagger spec."""
    expected_methods = {
        "ServiceOAuthPermissoes",
        "ServiceOAuth",
        "ServiceHidrosatSerieDados",
        "ServiceHidrosatInventarioEstacoes",
        "ServiceHidroinfoanaSerieTelemetricaDetalhada",
        "ServiceHidroinfoanaSerieTelemetricaAdotada",
        "ServiceHidroUF",
        "ServiceHidroSubBacia",
        "ServiceHidroSerieVazao",
        "ServiceHidroSerieSedimentos",
        "ServiceHidroSerieResumoDescarga",
        "ServiceHidroSerieQA",
        "ServiceHidroSeriePerfilTransversal",
        "ServiceHidroSerieGranulometria",
        "ServiceHidroSerieCurvaDescarga",
        "ServiceHidroSerieCotas",
        "ServiceHidroSerieChuva",
        "ServiceHidroRio",
        "ServiceHidroMunicipio",
        "ServiceHidroInventarioEstacoes",
        "ServiceHidroEntidade",
        "ServiceHidroBacia",
    }
    for method_name in expected_methods:
        assert hasattr(HidroWebWrapper, method_name)
        assert callable(getattr(HidroWebWrapper, method_name))


def test_constants_collections_are_tuples():
    """Ensures constant collections in HidroWebConsts are immutable tuples."""
    for name in (
        "PARAMVALUE_VALIDFILTERS",
        "PARAMVALUE_VALIDSTATES",
        "PARAMVALUE_VALIDTIMERANGES",
        "HTTP_SUCCESSES",
        "HTTP_REDIRECTS",
        "HTTP_CLIENTERRORS",
        "HTTP_SERVERERRORS",
    ):
        assert isinstance(getattr(hwc, name), tuple), f"{name} should be a tuple"


def test_type_stub_exists_and_parses():
    """Ensures HidroWebWrapper.pyi exists and has valid Python stub syntax."""
    import ast
    from pathlib import Path

    stub_path = Path(hidroweb_wrapper.__file__).parent / "HidroWebWrapper.pyi"
    assert stub_path.exists()
    ast.parse(stub_path.read_text(encoding="utf-8"))

        