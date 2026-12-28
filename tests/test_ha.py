"""
Kör paketen i en riktig Home Assistant med låtsad pump, Tibber och väder.

    pip install pytest-homeassistant-custom-component
    pytest tests/test_ha.py
"""
import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml
from homeassistant.core import SupportsResponse
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

ROT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Stockholm")
TEMP, VV, EL = "number.thermostat_hc1_manualtemp", "select.thermostat_dhw_mode", "switch.boiler_auxheateroff"
RUM = "sensor.thermostat_hc1_currtemp"
VARDEN = {"vp_bas_rumstemp": 20, "vp_min_rumstemp": 19.5, "vp_forvarm_hojning": 0.5, "vp_dyr_sankning": 1,
          "vp_antal_dyra": 6, "vp_max_dyra_i_rad": 3, "vp_min_dyra_i_rad": 2, "vp_forvarm_timmar": 2,
          "vp_dyr_marginal": 10, "vp_forvarm_marginal": 15, "vp_kall_grans": -5, "vp_ingen_sankning_under": -15,
          "vp_kyla_forvarm": 5, "vp_aterhamtning_krav": 10, "vp_vv_marginal": 20, "vp_vv_billiga": 3,
          "vp_vv_min_tank": 40, "vp_min_prisskillnad": 20, "vp_eltillskott_min_ute": -5}


class Anlaggning:
    """Topp kl 17-19 (3 kr), annars 2 kr. Prognosen börjar alltid på NÄSTA timme."""

    def __init__(self, hass, freezer):
        self.hass, self.freezer, self.ute, self.skrivet = hass, freezer, 3.0, []

    async def klocka(self, h, m=2, s=1):
        t = datetime.datetime(2026, 12, 21, h, m, s, tzinfo=TZ)
        self.freezer.move_to(t)
        async_fire_time_changed(self.hass, t)
        for _ in range(3):                     # plan -> läge -> automation
            await self.hass.async_block_till_done()

    async def satt(self, entity, varde):
        self.hass.states.async_set(entity, varde)
        await self.hass.async_block_till_done()

    async def strom(self, namn, pa):
        await self.hass.services.async_call("input_boolean", "turn_on" if pa else "turn_off",
                                            {"entity_id": f"input_boolean.{namn}"}, blocking=True)
        await self.hass.async_block_till_done()

    def ar(self, entity):
        return self.hass.states.get(entity).state


@pytest.fixture
async def vp(hass, freezer):
    await hass.config.async_set_time_zone("Europe/Stockholm")
    freezer.move_to(datetime.datetime(2026, 12, 21, 15, 50, tzinfo=TZ))
    a = Anlaggning(hass, freezer)

    async def priser(call):
        start = dt_util.start_of_local_day()
        return {"prices": {"Hem": [
            {"start_time": (start + datetime.timedelta(hours=i)).isoformat(),
             "price": 3.0 if i % 24 in (17, 18, 19) else 2.0} for i in range(48)]}}

    async def prognos(call):
        nu = dt_util.now().replace(minute=0, second=0, microsecond=0)
        return {"weather.hem": {"forecast": [
            {"datetime": (nu + datetime.timedelta(hours=i)).isoformat(), "temperature": a.ute}
            for i in range(1, 48)]}}

    def skriv(nyckel):
        async def tjanst(call):
            for e in call.data["entity_id"] if isinstance(call.data["entity_id"], list) else [call.data["entity_id"]]:
                v = {"turn_on": "on", "turn_off": "off"}.get(call.service) or str(call.data[nyckel])
                a.skrivet.append((e, v))
                if hass.states.get(e).state != "unavailable":
                    hass.states.async_set(e, v)
        return tjanst

    hass.services.async_register("tibber", "get_prices", priser, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("weather", "get_forecasts", prognos, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("number", "set_value", skriv("value"))
    hass.services.async_register("select", "select_option", skriv("option"))
    for t in ("turn_on", "turn_off"):
        hass.services.async_register("switch", t, skriv(None))
    hass.services.async_register("logbook", "log", lambda call: None)
    hass.services.async_register("persistent_notification", "dismiss", lambda call: None)
    for e, v in {TEMP: "20", VV: "Eko+", EL: "off", RUM: "20.1", "sensor.boiler_dhw_curtemp": "45",
                 "sensor.boiler_outdoortemp": "3", "weather.hem": "cloudy"}.items():
        hass.states.async_set(e, v)

    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    for d in ("input_boolean", "input_select", "input_number", "template", "automation"):
        assert await async_setup_component(hass, d, {d: cfg[d]})
        await hass.async_block_till_done()
    for k in cfg["input_number"]:
        await hass.services.async_call("input_number", "set_value",
                                       {"entity_id": f"input_number.{k}", "value": VARDEN[k]}, blocking=True)
    await hass.async_block_till_done()
    a.skrivet.clear()
    return a


async def test_dyrt_block_sanker_och_atergar(vp):
    await vp.strom("vp_prisstyrning", True)
    await vp.klocka(16)
    assert vp.ar("sensor.vp_lage") == "forvarm" and float(vp.ar(TEMP)) == 20.5
    await vp.klocka(17)
    assert vp.ar("sensor.vp_lage") == "dyr" and float(vp.ar(TEMP)) == 19
    await vp.klocka(20)
    assert vp.ar("sensor.vp_lage") == "normal" and float(vp.ar(TEMP)) == 20
    assert vp.ar(VV) == "Eko+", "varmvattnet ska inte röras när VV-styrningen är av"


@pytest.mark.parametrize("ute,vantat", [(3.0, 19), (-18.0, 20)])
async def test_koldskydd_nar_prognosen_borjar_nasta_timme(vp, ute, vantat):
    vp.ute = ute
    await vp.strom("vp_prisstyrning", True)
    for h in (17, 18, 19):
        await vp.klocka(h)
        assert float(vp.ar(TEMP)) == vantat, h


async def test_avslagen_under_ems_avbrott_aterstalls(vp):
    await vp.strom("vp_prisstyrning", True)
    await vp.klocka(17)
    assert float(vp.ar(TEMP)) == 19
    await vp.satt(TEMP, "unavailable")
    await vp.strom("vp_prisstyrning", False)
    await vp.satt(TEMP, "19")                  # kontakten tillbaka
    assert float(vp.ar(TEMP)) == 20
    assert vp.ar("input_boolean.vp_intern_temp") == "off"
    await vp.satt(TEMP, "22")                  # egen ändring lämnas i fred
    await vp.klocka(17, 15, 0)
    assert vp.ar(TEMP) == "22"


async def test_avslagen_ror_inte_eget_varmvattenlage(vp):
    await vp.satt(VV, "Komfort")
    await vp.strom("vp_prisstyrning", True)
    await vp.klocka(17)
    await vp.strom("vp_prisstyrning", False)
    assert vp.ar(VV) == "Komfort" and not [x for x in vp.skrivet if x[0] in (VV, EL)]


async def test_vv_styrning_anvander_normallaget(vp):
    assert vp.ar("input_select.vp_vv_normallage") == "Eko+"
    await vp.strom("vp_prisstyrning", True)
    await vp.strom("vp_styr_varmvatten", True)
    assert vp.ar(VV) == "Eko+"
    await vp.hass.services.async_call("input_select", "select_option", {
        "entity_id": "input_select.vp_vv_normallage", "option": "Eko"}, blocking=True)
    await vp.hass.async_block_till_done()
    assert vp.ar(VV) == "Eko"
    await vp.klocka(17)
    assert vp.ar(VV) == "Eko+"
    await vp.strom("vp_styr_varmvatten", False)
    assert vp.ar(VV) == "Eko" and float(vp.ar(TEMP)) == 19


async def test_elpatron_blockeras_och_slapps(vp):
    await vp.strom("vp_prisstyrning", True)
    await vp.strom("vp_styr_eltillskott", True)
    await vp.klocka(17)
    assert vp.ar(EL) == "on"
    await vp.strom("vp_styr_eltillskott", False)
    assert vp.ar(EL) == "off"


async def test_rumsskydd_med_hysteres(vp):
    await vp.strom("vp_prisstyrning", True)
    await vp.klocka(17)
    await vp.satt(RUM, "19.6")
    await vp.klocka(17, 15, 0)
    assert float(vp.ar(TEMP)) == 19            # över min: sänkningen ligger kvar
    await vp.satt(RUM, "19.4")
    assert float(vp.ar(TEMP)) == 20            # under min: släpps direkt
    await vp.satt(RUM, "19.6")
    await vp.klocka(17, 30, 0)
    assert float(vp.ar(TEMP)) == 20            # pendlar inte tillbaka
    await vp.satt(RUM, "19.8")
    await vp.klocka(17, 45, 0)
    assert float(vp.ar(TEMP)) == 19


async def test_pris_mot_snitt_nya_namn_samma_id(hass, tmp_path, monkeypatch):
    """Läser paketen som HA gör: nya visningsnamn, oförändrade entitets-id."""
    from homeassistant import config as conf_util, core_config
    (tmp_path / "packages").mkdir()
    for f in (ROT / "packages").glob("*.yaml"):
        (tmp_path / "packages" / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "configuration.yaml").write_text("homeassistant:\n  packages: !include_dir_named packages\n")
    monkeypatch.setattr(hass.config, "config_dir", str(tmp_path))
    cfg = await conf_util.async_hass_config_yaml(hass)
    await core_config.async_process_ha_core_config(hass, cfg["homeassistant"])
    for d in ("template", "utility_meter"):
        assert await async_setup_component(hass, d, {d: cfg[d]})
    await hass.async_block_till_done()
    for e, namn in {"sensor.vp_besparing": "VP pris mot snitt",
                    "sensor.vp_besparing_idag": "VP pris mot snitt idag",
                    "sensor.vp_besparing_manad": "VP pris mot snitt månad"}.items():
        assert hass.states.get(e) is not None, e
        assert hass.states.get(e).name == namn


@pytest.mark.parametrize("entitet", [None, "unavailable"])
async def test_utan_vader_raknas_planen_anda(vp, entitet):
    vp.hass.services.async_remove("weather", "get_forecasts")
    if entitet:
        await vp.satt("weather.hem", entitet)
    else:
        vp.hass.states.async_remove("weather.hem")
    await vp.strom("vp_prisstyrning", True)
    fore = vp.hass.states.get("sensor.vp_elplan").attributes["uppdaterad"]
    await vp.klocka(17)
    a = vp.hass.states.get("sensor.vp_elplan").attributes
    assert a["uppdaterad"] != fore and a["vader_ok"] is False and a["tibber_ok"] is True
    assert vp.ar("sensor.vp_lage") == "dyr" and float(vp.ar(TEMP)) == 19


async def test_med_vader_sparas_prognosen(vp):
    await vp.klocka(16)
    a = vp.hass.states.get("sensor.vp_elplan").attributes
    assert a["vader_ok"] is True and len(a["prognos"]) > 20
    assert any(x["ute"] == 3.0 for x in a["plan"])
