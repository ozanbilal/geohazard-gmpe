import base64
from pathlib import Path

import numpy
import pytest
from fastapi.testclient import TestClient
from openquake.hazardlib import imt as imt_module
from openquake.hazardlib import valid
from openquake.hazardlib.contexts import get_mean_stds

from gmpe_service import compute
from gmpe_service.app import MAX_BODY_BYTES, app

RUPTURE = (Path(__file__).parent / "data" / "rupture_model.xml").read_bytes()
GSIMS = ["AkkarEtAlRjb2014", "BooreEtAl2014", "KaleEtAl2015Turkey"]
IMTS = ["PGA", "SA(0.2)", "SA(1.0)"]
SITES = [compute.Site(29.5, 40.0, 760.0, True), compute.Site(30.5, 40.8, 400.0, False),
         compute.Site(35.0, 45.0, 760.0, True)]  # üçüncüsü 300 km'den uzak


def test_scenario_returns_finite_values_for_sites_in_range():
    out = compute.scenario(RUPTURE, SITES, GSIMS, IMTS)
    assert out["magnitude"] == 7.1 and out["rake"] == 90.0
    d = out["distances"]
    assert d["rjb"][0] is not None and d["rrup"][0] >= d["rjb"][0] >= 0
    assert d["rjb"][1] > d["rjb"][0]
    assert all(d[name][2] is None for name in compute.DISTANCES)
    # GSIM rx/ry0 istemese de menzil içindeki sahada dört mesafe dolu (None = yalnız menzil dışı)
    assert all(isinstance(d[name][k], float) for name in compute.DISTANCES for k in (0, 1))
    for g in GSIMS:
        for i in IMTS:
            block = out["results"][g][i]
            assert block["mean_ln"][2] is None
            assert all(isinstance(block[k][0], float) for k in ("mean_ln", "sigma", "tau", "phi"))
            assert block["mean_ln"][0] > block["mean_ln"][1]  # yakın kaya saha daha büyük (PGA dahil)
            assert block["sigma"][0] > 0


def test_values_equal_engine_gsim_on_same_context():
    """Servisin yolunu (kırılma → ContextMaker) motorun düz ``get_mean_stds``'iyle karşılaştır."""
    out = compute.scenario(RUPTURE, SITES[:2], ["BooreEtAl2014"], ["SA(1.0)"])
    d = out["distances"]
    ctx = numpy.recarray(2, dtype=[(n, float) for n in
                                   ("mag", "rake", "rjb", "vs30", "sids")])
    ctx.mag, ctx.rake = 7.1, 90.0
    ctx.rjb = d["rjb"][:2]
    ctx.vs30 = [760.0, 400.0]
    ctx.sids = [0, 1]
    mean, sig, tau, phi = get_mean_stds(valid.gsim("BooreEtAl2014"), ctx,
                                        [imt_module.from_string("SA(1.0)")])
    block = out["results"]["BooreEtAl2014"]["SA(1.0)"]
    numpy.testing.assert_allclose(block["mean_ln"], mean[0], rtol=1e-12)
    numpy.testing.assert_allclose(block["sigma"], sig[0], rtol=1e-12)


@pytest.mark.parametrize("gsims,imts,code", [
    (["NoSuchModel"], ["PGA"], "unknown_gsim"),
    (["BooreEtAl2014"], ["XYZ"], "unknown_imt"),
    (["ChiouYoungs2014"], ["PGA"], "missing_site_param"),
    (["BooreEtAl2014", "BindiEtAl2014Rjb"], ["PGA", "SA(3.5)"], "imt_not_supported"),  # Bindi14 en çok 3 s
    (["KaleEtAl2015Turkey"], ["PGD"], "imt_not_supported"),
])
def test_input_errors(gsims, imts, code):
    with pytest.raises(compute.ComputeError) as err:
        compute.scenario(RUPTURE, SITES, gsims, imts)
    assert err.value.code == code


def test_work_budget():
    grid = [compute.Site(29.0 + 0.01 * i, 40.0, 760.0, False) for i in range(compute.MAX_SITES)]
    with pytest.raises(compute.ComputeError) as err:
        compute.scenario(RUPTURE, grid, GSIMS, ["PGA", "SA(0.2)", "SA(0.5)", "SA(1.0)", "SA(2.0)"])
    assert err.value.code == "request_too_large"
    out = compute.scenario(RUPTURE, grid, GSIMS[:1], IMTS)  # 2500 × 1 × 3: bütçe içinde
    assert len(out["distances"]["rjb"]) == compute.MAX_SITES


def test_bad_rupture():
    with pytest.raises(compute.ComputeError) as err:
        compute.scenario(b"<nrml/>", SITES, GSIMS, IMTS)
    assert err.value.code == "rupture_invalid"


def _body(**over):
    body = {"rupture_xml_b64": base64.b64encode(RUPTURE).decode(), "gsims": ["BooreEtAl2014"],
            "imts": ["PGA"], "sites": [{"lon": 29.5, "lat": 40.0, "vs30": 760, "vs30measured": True}]}
    return {**body, **over}


def test_http_requires_key(monkeypatch):
    monkeypatch.setenv("GMPE_SERVICE_KEY", "k" * 32)
    client = TestClient(app)
    assert client.post("/v1/scenario", json=_body()).status_code == 401
    assert client.post("/v1/scenario", json=_body(), headers={"X-Service-Key": "x"}).status_code == 401
    ok = client.post("/v1/scenario", json=_body(), headers={"X-Service-Key": "k" * 32})
    assert ok.status_code == 200 and ok.json()["results"]["BooreEtAl2014"]["PGA"]["mean_ln"][0] < 0
    bad = client.post("/v1/scenario", json=_body(gsims=["Nope"]), headers={"X-Service-Key": "k" * 32})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "unknown_gsim"


def test_guard_rejects_before_reading_body(monkeypatch):
    monkeypatch.setenv("GMPE_SERVICE_KEY", "k" * 32)
    client = TestClient(app)
    big = b"x" * (MAX_BODY_BYTES + 1)
    headers = {"Content-Type": "application/json"}
    assert client.post("/v1/scenario", content=big, headers=headers).status_code == 401  # anahtarsız: gövde okunmaz
    assert client.post("/v1/scenario", content=big, headers={**headers, "X-Service-Key": "k" * 32}).status_code == 413
    fine = client.post("/v1/scenario", json=_body(rupture_mesh_spacing=0.5), headers={"X-Service-Key": "k" * 32})
    assert fine.status_code == 422  # ağ < 1 km reddedilir (GeoHazard ile aynı sınır)
    long_name = client.post("/v1/scenario", json=_body(gsims=["A" * 101]), headers={"X-Service-Key": "k" * 32})
    assert long_name.status_code == 422


def test_http_without_configured_key_is_unavailable(monkeypatch):
    monkeypatch.delenv("GMPE_SERVICE_KEY", raising=False)
    assert TestClient(app).post("/v1/scenario", json=_body()).status_code == 503


def test_health_and_source():
    client = TestClient(app)
    assert client.get("/health").json()["engine"].startswith("3.23")
    assert client.get("/source").json()["license"].startswith("AGPL")


def test_vertical_fault_rjb_from_planar_rupture():
    """GeoHazard dikey fayı iz parçası başına planarSurface yazar (motorun dikey kite Rjb hatası:
    sınır yalnız uç profillerden, 40 km ötesi köşe uzaklığı). Fixture GeoHazard çekirdeğinin çıktısı
    (``tests/data/nrml/multifault_vertical/out/scenario/rupture_model.xml``)."""
    xml = (Path(__file__).parent / "data" / "rupture_vertical_planar.xml").read_bytes()
    sites = [compute.Site(28.6, 40.8, 760.0, False), compute.Site(28.25, 40.775, 760.0, False),
             compute.Site(28.65, 40.593, 760.0, False)]
    d = compute.scenario(xml, sites, ["BooreEtAl2014"], ["PGA"])["distances"]
    assert d["rjb"][0] < 0.5 and d["rjb"][1] < 0.5  # iz üstü: kırık köşesi ve parça ortası
    assert all(rjb <= rrup + 0.05 for rjb, rrup in zip(d["rjb"], d["rrup"]))
    assert 21.0 < d["rjb"][2] < 24.0  # SimpleFaultSurface: 22,3 km (kite ile 63,7 km çıkıyordu)

@pytest.mark.parametrize("requested,unique", [
    (["PGA", "PGA"], ["PGA"]),
    (["SA(1.0)", "PGA", "SA(1.00)", "SA(0.2)"], ["SA(1.0)", "PGA", "SA(0.2)"]),
])
def test_http_duplicate_imts_match_unique_request(monkeypatch, requested, unique):
    monkeypatch.setenv("GMPE_SERVICE_KEY", "k" * 32)
    client = TestClient(app)
    headers = {"X-Service-Key": "k" * 32}
    expected = client.post("/v1/scenario", json=_body(imts=unique), headers=headers)
    actual = client.post("/v1/scenario", json=_body(imts=requested), headers=headers)
    assert expected.status_code == actual.status_code == 200
    assert actual.json() == expected.json()
    assert list(actual.json()["results"]["BooreEtAl2014"]) == unique
