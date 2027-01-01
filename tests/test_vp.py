"""
Tester för VP prisstyrning – körs utan Home Assistant.

    pip install pyyaml jinja2
    python tests/test_vp.py

1. Alla YAML-filer är giltiga och alla Jinja-mallar kompilerar.
2. Simulering: planlogiken körs timme för timme i 3 dygn för 10 prisprofiler
   med Tibbers publiceringsregel (morgondagens priser ~13:15), 15-minuters-
   priser och ett Tibber-avbrott. Varje timmes läge jämförs med ett facit där
   alla priser är kända. Avvikelser tillåts bara första dygnet (inga sparade
   priser från dagen före).
3. Styrbeslut: börvärde, varmvattenläge och elpatron för typ- och kantfall.
4. Blocklängd: inga ensamma dyra timmar när "minst i rad" = 2, aldrig fler än
   "max i rad" och minst 2 normala timmar mellan blocken.
5. Återhämtning och varmvattenlönsamhet: dyrt block slopas om priset efteråt
   inte faller tillräckligt; VV-timmar bara när de är tydligt under snittet.
6. Väder: prognosen tolkas, kallt ute ger högst 2 dyra i rad, mycket kallt
   ingen sänkning, kommande temperaturfall ger förvärmning. Gäller även när
   prognosen börjar först nästa timme.
7. Sommartid: rätt klocktimme och rätt dyra timmar runt omställningarna.
8. Minsta prisskillnad i öre, och att förvärmning 0 inte räknas som förvärmning.
9. Bästa block: ur en lång dyr period väljs timmarna som sparar mest, dvs. där
   elen blir billigast efteråt, inte bara de dyraste.
10. Facit: blockvalet och varmvattenperioden räknas om i ren Python och jämförs med mallen för 300
    slumpade dygn och inställningar. Planen får inte ändras vid midnatt.

Automationen testas i en riktig Home Assistant i tests/test_ha.py.
"""
import datetime
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

import jinja2
import yaml

ROT = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Stockholm")
FEL = []


def f_float(v, d=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def f_int(v, d=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return d


def mall(cfg, namn):
    """Hämtar variabel-mallen `namn` ur planens action-sekvens."""
    for steg in cfg["template"][0]["action"]:
        if namn in steg.get("variables", {}):
            return steg["variables"][namn]
    raise KeyError(namn)


def ny_env():
    env = jinja2.Environment()
    env.filters["float"] = f_float
    env.filters["int"] = f_int
    for namn in ("as_datetime", "as_local", "regex_replace"):
        env.filters[namn] = lambda v, *a, **k: v
    env.filters["as_timestamp"] = lambda v: v.timestamp()
    env.filters["timestamp_custom"] = lambda v, fmt, local=True, *a: (
        datetime.datetime.fromtimestamp(v, TZ).strftime(fmt))
    env.tests["number"] = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    env.globals["as_timestamp"] = lambda v: (
        datetime.datetime.fromisoformat(v) if isinstance(v, str) else v).timestamp()
    return env


# ---------------------------------------------------------------- 1. syntax
def test_syntax():
    env = ny_env()
    antal = 0

    def walk(o, väg):
        nonlocal antal
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{väg}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{väg}[{i}]")
        elif isinstance(o, str) and ("{{" in o or "{%" in o):
            try:
                env.parse(o)
                antal += 1
            except jinja2.TemplateSyntaxError as e:
                FEL.append(f"Mall {väg}: {e}")

    for fil in sorted(list(ROT.glob("packages/*.yaml")) + list(ROT.glob("dashboard/*.yaml"))):
        try:
            walk(yaml.safe_load(fil.read_text(encoding="utf-8")), fil.name)
        except yaml.YAMLError as e:
            FEL.append(f"YAML {fil.name}: {e}")
    print(f"[syntax] {antal} mallar kompilerar")


# ------------------------------------------------------------ 2. simulering
def test_simulering():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    T_PRISER = mall(cfg, "priser")
    T_PLAN = mall(cfg, "plan")
    T_LAGE = cfg["template"][1]["sensor"][0]["state"]
    inputs = {"input_number.vp_antal_dyra": "3", "input_number.vp_max_dyra_i_rad": "3",
              "input_number.vp_forvarm_timmar": "2", "input_number.vp_vv_billiga": "3",
              "input_number.vp_dyr_marginal": "10", "input_number.vp_forvarm_marginal": "15"}

    rek = {**inputs, "input_number.vp_antal_dyra": "6", "input_number.vp_max_dyra_i_rad": "2",
           "input_number.vp_dyr_marginal": "5",
           "input_number.vp_min_prisskillnad": "20", "input_number.vp_forvarm_hojning": "0"}
    for seed in range(1, 11):
        env = ny_env()
        inp = inputs if seed <= 5 else rek      # 6-10: rekommenderade inställningar
        env.globals["states"] = lambda e, inp=inp: inp.get(e, "unknown")
        rnd = random.Random(seed)
        start = datetime.datetime(2026, 12, 18, tzinfo=TZ)

        def pris(dt):
            h = dt.hour
            bas = (1.6 + 0.5 * math.exp(-((h - 8) ** 2) / 6) + 0.8 * math.exp(-((h - 18) ** 2) / 5)
                   - 0.3 * math.exp(-((h - 3) ** 2) / 8))
            return round(bas + rnd.uniform(-0.1, 0.1) + 0.2 * (dt.day % 3), 3)

        alla = {}
        t = start
        while t < start + datetime.timedelta(days=6):
            for q in range(4):
                k = t + datetime.timedelta(minutes=15 * q)
                alla[k] = pris(k)
            t += datetime.timedelta(hours=1)
        tim = defaultdict(list)
        for k, v in alla.items():
            tim[int(k.timestamp() // 3600)].append(v)
        alla_tim = [{"ts": ts, "p": round(sum(v) / len(v), 4)} for ts, v in sorted(tim.items())]

        class Svar:
            pass

        lagrat = {"p": None}

        def plan_for(now, priser_in=None, tibber_ok=True):
            today = now.replace(hour=0, minute=0, second=0, microsecond=0)
            env.globals["today_at"] = lambda: today
            env.globals["now"] = lambda: now
            env.globals["state_attr"] = lambda e, a: priser_in if priser_in is not None else lagrat["p"]
            ctx = {}
            if tibber_ok and priser_in is None:
                publ = now.hour > 13 or (now.hour == 13 and now.minute >= 15)
                slut = today + datetime.timedelta(days=2 if publ else 1)
                s = Svar()
                s.prices = {"Hem": [{"start_time": k.isoformat(), "price": v}
                                    for k, v in sorted(alla.items()) if today <= k < slut]}
                ctx["svar"] = s
            priser = eval(env.from_string(T_PRISER).render(**ctx))
            plan = eval(env.from_string(T_PLAN).render(priser=priser))
            env.globals["state_attr"] = lambda e, a: plan
            lage = env.from_string(T_LAGE).render().strip()
            return priser, plan, lage

        avv_dag1 = avv_senare = 0
        now = start + datetime.timedelta(days=1, minutes=2)
        while now < start + datetime.timedelta(days=4):
            tibber_ok = not (now.day == 20 and now.hour in (5, 6))
            priser, _, lage = plan_for(now, tibber_ok=tibber_ok)
            lagrat["p"] = priser
            _, _, facit = plan_for(now, priser_in=alla_tim)
            if lage != facit:
                if now.day == 19:
                    avv_dag1 += 1
                else:
                    avv_senare += 1
                    FEL.append(f"Simulering seed {seed} {now:%d %H:%M}: {lage} ≠ facit {facit}")
            now += datetime.timedelta(hours=1)
        print(f"[simulering] profil {seed}: avvikelser dygn 1 = {avv_dag1} (tillåtet), därefter = {avv_senare}")


# ------------------------------------------------------------ 3. styrbeslut
def test_styrbeslut():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    v = cfg["automation"][0]["variables"]
    env = ny_env()

    def kör(lage, rum, vv=False, ute="2", tank="48", nu="20", normal="Eko"):
        st = {"sensor.vp_lage": lage, "input_number.vp_bas_rumstemp": "20",
              "sensor.thermostat_hc1_currtemp": rum, "input_number.vp_min_rumstemp": "19.5",
              "sensor.boiler_outdoortemp": ute, "input_number.vp_forvarm_hojning": "1",
              "input_number.vp_dyr_sankning": "1", "input_number.vp_eltillskott_min_ute": "-5",
              "number.thermostat_hc1_manualtemp": nu, "input_select.vp_vv_normallage": normal,
              "sensor.boiler_dhw_curtemp": tank,
              "input_number.vp_vv_min_tank": "40"}
        env.globals["states"] = lambda e: st.get(e, "unknown")
        env.globals["state_attr"] = lambda e, a: vv
        ctx = {}
        for k, t in v.items():
            r = env.from_string(t).render(**ctx).strip()
            ctx[k] = {"True": True, "False": False}.get(r, f_float(r, None) if f_float(r, None) is not None else r)
        return ctx["mal_temp"], ctx["vv_lage"], ctx["blockera_el"]

    fall = [
        (("dyr", "20.1"), (19.0, "Eko+", True)),
        (("dyr", "19.3"), (20.0, "Eko+", False)),          # för kallt -> ingen sänkning
        (("dyr", "unavailable"), (20.0, "Eko+", False)),   # rumstemp saknas -> ingen sänkning
        (("forvarm", "20"), (21.0, "Eko", False)),
        (("normal", "20", True), (20.0, "Komfort", False)),
        (("okand", "20", True), (20.0, "Eko", False)),     # inga priser -> grundläge
        (("dyr", "20", False, "-8"), (19.0, "Eko+", False)),  # kallt ute -> elpatron tillåten
        (("dyr", "20", False, "2", "38"), (19.0, "Eko", True)),   # tanken låg -> ingen Eko+
        (("dyr", "20", False, "2", "unavailable"), (19.0, "Eko", True)),  # tanktemp saknas -> ingen Eko+
        (("dyr", "19.6"), (20.0, "Eko+", False)),          # hysteres: ny sänkning kräver 19,8
        (("dyr", "19.6", False, "2", "48", "19"), (19.0, "Eko+", True)),  # pågående hålls till 19,5
        (("dyr", "19.4", False, "2", "48", "19"), (20.0, "Eko+", False)),  # släpps under 19,5
        (("normal", "20", False, "2", "48", "20", "Eko+"), (20.0, "Eko+", False)),  # eget normalläge
    ]
    for args, väntat in fall:
        fick = kör(*args)
        if fick != väntat:
            FEL.append(f"Styrbeslut {args}: fick {fick}, väntat {väntat}")
    print(f"[styrbeslut] {len(fall)} fall testade")


# ------------------------------------------------- 5. återhämtning och VV
def test_aterhamtning_vv():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    T_PLAN = mall(cfg, "plan")
    env = ny_env()
    today = datetime.datetime(2026, 12, 21, tzinfo=TZ)
    env.globals["today_at"] = lambda: today
    h0 = int(today.timestamp() // 3600)
    inp = {"input_number.vp_antal_dyra": "6", "input_number.vp_max_dyra_i_rad": "3",
           "input_number.vp_min_dyra_i_rad": "2", "input_number.vp_forvarm_timmar": "2",
           "input_number.vp_vv_billiga": "3", "input_number.vp_dyr_marginal": "10",
           "input_number.vp_forvarm_marginal": "15", "input_number.vp_aterhamtning_krav": "10",
           "input_number.vp_vv_marginal": "20"}
    env.globals["states"] = lambda e: inp.get(e, "unknown")

    def plan_for(priser_per_timme):
        pr = [{"ts": h0 - 10 + i, "p": p} for i, p in enumerate(priser_per_timme)]
        return {p["ts"] - h0: p for p in eval(env.from_string(T_PLAN).render(priser=pr))}

    bas = [1.5] * 58
    # Fall A: topp 17-18 följd av kraftigt prisfall -> dyrt block behålls
    a = list(bas)
    for h, p in {16: 2.0, 17: 3.0, 18: 3.0, 19: 1.6, 20: 1.5}.items():
        a[h + 10] = p
    pa = plan_for(a)
    if not (pa[17]["lage"] == "dyr" and pa[18]["lage"] == "dyr"):
        FEL.append(f"Återhämtning A: 17-18 borde vara dyra, fick {pa[17]['lage']}/{pa[18]['lage']}")
    # Fall B: samma topp men lika dyrt efteråt -> blocket slopas
    b = list(a)
    for h in list(range(11, 17)) + list(range(19, 25)):   # lika dyrt länge både före och efter
        b[h + 10] = 2.95
    pb = plan_for(b)
    if any(pb[h]["lage"] == "dyr" for h in (17, 18)):
        FEL.append("Återhämtning B: 17-18 borde slopas när priset både före och efter är lika högt")
    # Fall E: lika dyrt efteråt men billigt före -> blocket behålls och förvärm före
    e = list(bas)
    for h, p in {6: 1.9, 7: 2.3, 8: 2.58, 9: 2.55, 10: 2.47, 11: 2.46, 12: 2.43, 13: 2.43,
                 14: 2.43, 15: 2.43, 16: 2.43}.items():
        e[h + 10] = p
    pe = plan_for(e)
    if not (pe[8]["lage"] == "dyr" and pe[9]["lage"] == "dyr"):
        FEL.append(f"Förvärm före E: 08-09 borde vara dyra, fick {pe[8]['lage']}/{pe[9]['lage']}")
    if pe[6]["lage"] != "forvarm":
        FEL.append(f"Förvärm före E: 06 borde vara förvärm, fick {pe[6]['lage']}")
    # Fall C: platt natt (bara 10 % under snitt) -> inga VV-timmar
    c = [2.3] * 58
    for h in range(24, 30):
        c[h + 10] = 2.07
    if any(p["vv"] for p in plan_for(c).values()):
        FEL.append("VV C: inga VV-timmar väntat när natten bara är 10 % billigare")
    # Fall F: billigast 23 samt 04-05 (som natten till 1 jan) -> bara 04-05, ingen ensam timme
    f = [1.5] * 58
    for h, p in {-1: 0.60, 0: 0.8, 1: 0.8, 2: 0.8, 3: 0.75, 4: 0.61, 5: 0.61, 6: 0.8}.items():
        f[h + 10] = p
    inp["input_number.vp_vv_billiga"] = "2"
    vf = [h for h, x in plan_for(f).items() if x["vv"] and h < 14]
    inp["input_number.vp_vv_billiga"] = "3"
    if vf != [4, 5]:
        FEL.append(f"VV F: väntat en laddning 04-05, fick {vf}")
    # Fall D: djup natt (35 % under snitt) -> VV-timmar finns
    d = [2.3] * 58
    for h in range(24, 30):
        d[h + 10] = 1.5
    if not any(p["vv"] for p in plan_for(d).values()):
        FEL.append("VV D: VV-timmar väntat när natten är 35 % billigare")
    print("[återhämtning/VV] 6 fall testade")


# ------------------------------------------------------------------ 6. väder
def test_vader():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    T_PLAN = mall(cfg, "plan")
    T_PROG = mall(cfg, "prognos_ny")
    env = ny_env()
    today = datetime.datetime(2026, 12, 21, tzinfo=TZ)
    env.globals["today_at"] = lambda: today
    h0 = int(today.timestamp() // 3600)
    inp = {"input_number.vp_antal_dyra": "6", "input_number.vp_max_dyra_i_rad": "3",
           "input_number.vp_min_dyra_i_rad": "2", "input_number.vp_forvarm_timmar": "2",
           "input_number.vp_vv_billiga": "3", "input_number.vp_dyr_marginal": "10",
           "input_number.vp_forvarm_marginal": "15", "input_number.vp_aterhamtning_krav": "10",
           "input_number.vp_vv_marginal": "20", "input_number.vp_kall_grans": "-5",
           "input_number.vp_ingen_sankning_under": "-15", "input_number.vp_kyla_forvarm": "5"}
    env.globals["states"] = lambda e: inp.get(e, "unknown")

    # Prognossvar i HA:s format
    svar = {"weather.forecast_hem": {"forecast": [
        {"datetime": (today + datetime.timedelta(hours=h)).isoformat(), "temperature": -3.5 - h / 10}
        for h in range(3)]}}
    prog = eval(env.from_string(T_PROG).render(vader=svar))
    if len(prog) != 3 or prog[0]["ts"] != h0 or prog[0]["t"] != -3.5:
        FEL.append(f"Väder: prognosen tolkas fel: {prog[:1]}")

    pris = [1.5] * 58
    for h, p in {16: 2.0, 17: 3.0, 18: 3.0, 19: 3.0, 20: 1.4, 21: 1.4, 22: 1.4}.items():
        pris[h + 10] = p
    pr = [{"ts": h0 - 10 + i, "p": p} for i, p in enumerate(pris)]

    def plan(temp_fn):
        prognos = [{"ts": h0 + i, "t": temp_fn(i)} for i in range(-10, 48)]
        return {p["ts"] - h0: p for p in eval(env.from_string(T_PLAN).render(priser=pr, prognos=prognos))}

    mild = [h for h, p in plan(lambda i: 3).items() if p["lage"] == "dyr"]
    kallt = [h for h, p in plan(lambda i: -8).items() if p["lage"] == "dyr"]
    mkallt = [h for h, p in plan(lambda i: -18).items() if p["lage"] == "dyr"]
    if len(mild) != 3:
        FEL.append(f"Väder: 3 dyra timmar väntat vid +3 °C, fick {mild}")
    if not (1 <= len(kallt) <= 2):
        FEL.append(f"Väder: högst 2 dyra i rad väntat vid -8 °C, fick {kallt}")
    if mkallt:
        FEL.append(f"Väder: inga dyra timmar väntat vid -18 °C, fick {mkallt}")
    # Temperaturfall: 0 °C nu, -8 °C från kl 8 -> förvärm kl 3-6 (billigt)
    fall = plan(lambda i: 0 if i < 8 else -8)
    if not any(fall[h]["lage"] == "forvarm" for h in range(2, 8)):
        FEL.append("Väder: förvärmning väntad före temperaturfall")
    if fall[30]["lage"] == "forvarm":
        FEL.append("Väder: ingen förvärmning väntad när temperaturen är stabil")
    # Prognosen börjar på nästa timme: innevarande timme får inte bli "okänd" ute
    def nu_lage(nu, temp_fn):
        prognos = [{"ts": h0 + i, "t": temp_fn(i)} for i in range(nu + 1, 48)]
        return {p["ts"] - h0: p for p in eval(
            env.from_string(T_PLAN).render(priser=pr, prognos=prognos))}[nu]["lage"]
    for h in (17, 18, 19):
        if nu_lage(h, lambda i: -18) == "dyr":
            FEL.append(f"Väder: sänkning kl {h} vid -18 °C när prognosen börjar nästa timme")
    if nu_lage(6, lambda i: 0 if i < 8 else -8) != "forvarm":
        FEL.append("Väder: förvärmning uteblev när prognosen börjar nästa timme")
    # Tidigare hämtade timmar sparas och skrivs över av nya
    env.globals["state_attr"] = lambda e, a: [{"ts": h0 + 5, "t": 1.0}, {"ts": h0 + 6, "t": 1.0}]
    sparad = eval(env.from_string(mall(cfg, "prognos")).render(prognos_ny=[{"ts": h0 + 6, "t": -2.0}]))
    if [x["t"] for x in sparad] != [1.0, -2.0]:
        FEL.append(f"Väder: sparad prognos slås ihop fel: {sparad}")
    print("[väder] 11 fall testade")


# -------------------------------------------------------------- 7. sommartid
def test_sommartid():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    env = ny_env()
    env.globals["states"] = lambda e: "unknown"
    for datum in ((2027, 3, 27), (2027, 3, 28), (2027, 3, 29), (2026, 10, 24), (2026, 10, 25), (2026, 10, 26)):
        today = datetime.datetime(*datum, tzinfo=TZ)
        env.globals["today_at"] = lambda: today
        h0 = int(today.timestamp() // 3600)
        slut = int((today + datetime.timedelta(days=2)).timestamp() // 3600)
        # 2 kr alla timmar utom 17-19 lokal tid (3 kr) -> exakt de ska bli dyra
        lok = lambda ts: datetime.datetime.fromtimestamp(ts * 3600, TZ)
        pr = [{"ts": ts, "p": 3.0 if lok(ts).hour in (17, 18, 19) else 2.0} for ts in range(h0 - 10, slut)]
        for x in eval(env.from_string(mall(cfg, "plan")).render(priser=pr, prognos=[])):
            if x["h"] != lok(x["ts"]).hour:
                FEL.append(f"Sommartid {datum}: visar {x['h']}, klockan är {lok(x['ts']).hour}")
            if (x["lage"] == "dyr") != (x["h"] in (17, 18, 19)):
                FEL.append(f"Sommartid {datum}: kl {x['h']} blev {x['lage']}")
    print("[sommartid] 6 dygn testade")


# ------------------------------------------------- 8. minsta prisskillnad
def test_min_prisskillnad():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    env = ny_env()
    today = datetime.datetime(2026, 12, 27, tzinfo=TZ)
    env.globals["today_at"] = lambda: today
    h0 = int(today.timestamp() // 3600)
    inp = {"input_number.vp_antal_dyra": "6", "input_number.vp_max_dyra_i_rad": "2"}
    env.globals["states"] = lambda e: inp.get(e, "unknown")

    def lagen(pris, D, hojning):
        inp.update({"input_number.vp_min_prisskillnad": str(D), "input_number.vp_forvarm_hojning": str(hojning)})
        pl = eval(env.from_string(mall(cfg, "plan")).render(
            priser=[{"ts": h0 + h, "p": p} for h, p in pris.items()], prognos=[]))
        return {x["ts"] - h0: x for x in pl}

    def dyra(pl):
        return [h for h, x in pl.items() if x["lage"] == "dyr"]

    # 27 dec: billig dag (kl 10-23 ur panelen, resten antaget 0,17)
    billig = {h: 0.17 for h in range(-10, 24)}
    billig.update({12: .19, 13: .20, 14: .20, 15: .21, 16: .24, 17: .26, 18: .26, 19: .24,
                   20: .20, 21: .20, 22: .20, 23: .18})
    if not dyra(lagen(billig, 0, 0)):
        FEL.append("Prisskillnad: utan krav borde den billiga dagen få dyra block (annars testas inget)")
    if dyra(lagen(billig, 20, 0)) or any(x["vv"] for x in lagen(billig, 20, 0).values()):
        FEL.append("Prisskillnad: den billiga dagen ska lämnas i fred")
    # Samma form men tio gånger dyrare ska fortfarande styras
    if not dyra(lagen({h: p * 10 for h, p in billig.items()}, 20, 0)):
        FEL.append("Prisskillnad: dyr dag med stor skillnad ska styras")
    # Billigt före, lika dyrt efter: bara värt det om vi faktiskt förvärmer
    fore = {h: 2.0 for h in range(-10, 24)}
    fore.update({7: 2.0, 8: 2.6, 9: 2.6, 10: 2.55, 11: 2.55, 12: 2.55, 13: 2.55})
    inp["input_number.vp_antal_dyra"] = "2"
    if dyra(lagen(fore, 20, 0.5)) != [8, 9] or lagen(fore, 20, 0.5)[7]["lage"] != "forvarm":
        FEL.append("Prisskillnad: förvärmning på ska ge förvärm 07 och dyrt 08-09")
    utan = lagen(fore, 20, 0)      # 12-13 får bli dyrt (2,0 kr efteråt), men inte 08-09
    if utan[8]["lage"] != "normal" or utan[9]["lage"] != "normal" or utan[7]["lage"] != "normal":
        FEL.append("Prisskillnad: förvärmning 0 ska inte godkänna block via timmarna före")
    print("[prisskillnad] 5 fall testade")


# ------------------------------------------------------- 9. bästa block
def test_basta_block():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    T_PLAN = mall(cfg, "plan")
    env = ny_env()
    today = datetime.datetime(2026, 12, 28, tzinfo=TZ)
    env.globals["today_at"] = lambda: today
    h0 = int(today.timestamp() // 3600)
    inp = {"input_number.vp_antal_dyra": "6", "input_number.vp_max_dyra_i_rad": "2",
           "input_number.vp_dyr_marginal": "5",
           "input_number.vp_min_prisskillnad": "20", "input_number.vp_forvarm_hojning": "0"}
    env.globals["states"] = lambda e: inp.get(e, "unknown")

    def dyra(priser):
        pl = eval(env.from_string(T_PLAN).render(
            priser=[{"ts": h0 + i, "p": p} for i, p in enumerate(priser)], prognos=[]))
        return [x["ts"] - h0 for x in pl if x["lage"] == "dyr"]

    # Riktiga priser 28 dec 00 - 29 dec 18, kvällen därefter påhittad
    kand = [.19, .18, .19, .19, .19, .20, .23, .32, .48, .50, .46, .46, .47, .45, .52, .58, .58, .57, .54,
            .50, .47, .45, .40, .33, .30, .30, .27, .26, .26, .29, .40, .56, .71, .71, .71, .71, .69, .69,
            .76, .95, .97, .94, .95]
    fall = [([.60, .55, .50, .45, .40], [41, 42]),      # faller efter 18 -> 17-18, inte 15-16
            ([.90, .88, .85, .82, .80], [])]            # faller aldrig -> inget block
    for kvall, vantat in fall:
        if dyra(kand + kvall) != vantat:
            FEL.append(f"Bästa block, kväll {kvall}: fick {dyra(kand + kvall)}, väntat {vantat}")
    # Topp i mitten som faller direkt: de dyraste timmarna är också de bästa
    topp = [1.0] * 48
    topp[40:44] = [1.5, 3.0, 3.0, 1.5]
    if dyra(topp) != [41, 42]:
        FEL.append(f"Bästa block, spetsig topp: fick {dyra(topp)}, väntat [41, 42]")
    # 21 dec 14 - 22 dec 13 (riktiga priser): 19:00 är inte bland de 6 dyraste, men 18-19
    # sparar mest eftersom priset faller från 20
    d21 = [2.50, 2.52, 2.52, 2.50, 2.52, 2.41, 2.23, 2.09, 1.95, 2.04, 1.83, 1.86, 1.86, 1.86, 1.88, 1.89,
           2.06, 2.37, 2.58, 2.55, 2.47, 2.46, 2.43, 2.44]
    if dyra([2.0] * 14 + d21)[:2] != [18, 19]:
        FEL.append(f"Bästa block 21 dec: fick {dyra([2.0] * 14 + d21)}, väntat 18-19 först")
    # Facit: en dyr platå på 6 h följd av slumpad kväll. Räkna ut bästa 2 h för hand.
    antal = block = 0
    for seed in range(200):
        rnd = random.Random(seed)
        p = [1.0] * 48
        for i in range(39, 45):
            p[i] = round(rnd.uniform(2.0, 2.6), 3)
        for i in range(45, 48):
            p[i] = round(rnd.uniform(1.0, 1.4), 3)
        vinst = {s: (sum(p[s:s + 2]) - sum(p[s + 2:s + 4])) / 2 for s in range(39, 44)}
        s = max(vinst, key=vinst.get)
        d = dyra(p)
        antal += 1
        block += bool(d)
        if vinst[s] >= 0.21 and not {s, s + 1} <= set(d):
            FEL.append(f"Bästa block seed {seed}: fick {d}, väntat {s}-{s + 1} ({vinst[s]:.2f} kr)")
    print(f"[bästa block] 4 fall och {antal} slumpade dygn ({block} med block) testade")


# ------------------------------------------------------------- 10. facit
def facit_block(p, g):
    """Blockvalet i ren Python. p: {timme från midnatt: pris}, g: inställningar."""
    def dygn(h):
        return (h - 14) // 24

    def snitt(h):
        d = [v for t, v in p.items() if dygn(t) == dygn(h)]
        if len(d) < 24:
            d = [p[t] for t in sorted(p)[-24:]]
        return sum(d) / len(d)

    F = 0 if g["forvarm_hojning"] == 0 else min(g["forvarm_timmar"], 2)
    D, Q = g["min_prisskillnad"] / 100, g["aterhamtning_krav"] / 100
    kandidater = []
    for s in sorted(p):
        for n in range(min(2, g["max_dyra_i_rad"]), g["max_dyra_i_rad"] + 1):
            hs = list(range(s, s + n))
            if any(h not in p or p[h] <= snitt(h) for h in hs):
                continue
            pb = sum(p[h] for h in hs) / n
            if pb <= sum(snitt(h) for h in hs) / n * (1 + g["dyr_marginal"] / 100):
                continue
            sp = 0
            if all(s + n + k in p for k in range(n)):
                x = pb - sum(p[s + n + k] for k in range(n)) / n
                if x >= max(pb * Q / n, D):
                    sp = max(sp, x)
            fore = [p[s - k] for k in range(1, F + 1) if s - k in p]
            if fore and min(fore) <= min(pb * (1 - g["forvarm_marginal"] / 100), pb - D):
                sp = max(sp, pb - min(fore))
            if sp > 0:
                kandidater.append((round(sp * n, 4), pb, hs))
    valda = []
    for _, _, hs in sorted(kandidater, key=lambda c: (-c[0], -c[1])):
        krock = any((x[0] - hs[-1] - 1 < max(2, len(hs))) if hs[0] < x[0]
                    else (hs[0] - x[-1] - 1 < max(2, len(x))) for x in valda)
        for_manga = sum(len(x) for x in valda if dygn(x[0]) == dygn(hs[0])) + len(hs) > g["antal_dyra"]
        if not krock and not for_manga:
            valda.append(hs)
    return sorted(h for x in valda for h in x)


def facit_vv(p, g):
    """Billigaste sammanhängande M timmar per prisdygn, i ren Python."""
    M, ut = g["vv_billiga"], []
    for d in {(h - 14) // 24 for h in p}:
        hs = sorted(h for h in p if (h - 14) // 24 == d)
        full = [p[h] for h in hs] if len(hs) == 24 else [p[h] for h in sorted(p)[-24:]]
        snitt = sum(full) / len(full)
        val = []
        for s in hs:
            w = list(range(s, s + M))
            if M and w[-1] <= hs[-1] and all(p[h] <= snitt for h in w):
                m = round(sum(p[h] for h in w) / M, 4)
                if m <= round(snitt, 4) * (1 - g["vv_marginal"] / 100) and round(snitt, 4) - m >= g["min_prisskillnad"] / 100:
                    val.append((m, -s, w))
        if val:
            ut += min(val)[2]
    return sorted(ut)


def test_facit():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    env = ny_env()
    T_PLAN = env.from_string(mall(cfg, "plan"))
    timmar = 0
    for seed in range(300):
        rnd = random.Random(seed)
        g = {"antal_dyra": rnd.choice([2, 4, 6, 8]), "max_dyra_i_rad": rnd.choice([1, 2, 2, 3, 4]),
             "min_dyra_i_rad": 2, "min_prisskillnad": rnd.choice([0, 10, 20, 40]),
             "forvarm_hojning": rnd.choice([0, 0, 0.5]), "forvarm_timmar": rnd.choice([1, 2, 3]),
             "forvarm_marginal": 15, "aterhamtning_krav": rnd.choice([5, 10]),
             "dyr_marginal": rnd.choice([0, 5, 10]),
             "vv_billiga": rnd.choice([0, 1, 2, 2, 3, 4]), "vv_marginal": rnd.choice([10, 20])}
        env.globals["states"] = lambda e, g=g: str(g.get(e.split(".vp_")[-1], "unknown"))
        niva, sv = rnd.uniform(.3, 2.5), rnd.uniform(.1, .7)
        p = {h: round(niva * (1 + sv * (math.exp(-((h % 24 - 8) ** 2) / rnd.uniform(3, 9))
                                        + 1.3 * math.exp(-((h % 24 - 18) ** 2) / rnd.uniform(3, 12))
                                        - .6 * math.exp(-((h % 24 - 3) ** 2) / 9)) + rnd.gauss(0, .05)), 4)
             for h in range(-34, 48)}

        def plan(dag, p=p):
            midnatt = datetime.datetime(2026, 12, 22 + dag, tzinfo=TZ)
            env.globals["today_at"] = lambda: midnatt
            h0 = int(datetime.datetime(2026, 12, 22, tzinfo=TZ).timestamp() // 3600)
            return {x["ts"] - h0: (x["lage"], x["vv"]) for x in eval(T_PLAN.render(
                priser=[{"ts": h0 + h, "p": v} for h, v in p.items() if h >= 24 * dag - 34], prognos=[]))}

        idag, imorgon = plan(0), plan(1)
        dyr = sorted(h for h, l in idag.items() if l[0] == "dyr")
        vv = sorted(h for h, l in idag.items() if l[1])
        if vv != [h for h in facit_vv(p, g) if h >= -10]:
            FEL.append(f"Facit VV seed {seed} {g}: mall {vv}, facit {facit_vv(p, g)}")
        if dyr != [h for h in facit_block(p, g) if h >= -10]:
            FEL.append(f"Facit seed {seed} {g}: mall {dyr}, facit {facit_block(p, g)}")
        for h in range(24, 38):                 # samma prisdygn, sett före och efter midnatt
            timmar += 1
            if idag[h] != imorgon[h]:
                FEL.append(f"Midnatt seed {seed}: kl {h - 24} var {idag[h]}, blev {imorgon[h]}")
    print(f"[facit] 300 slumpade dygn lika med facit, {timmar} timmar jämförda över midnatt")


# ------------------------------------------------------------ 4. blocklängd
def test_blocklangd():
    cfg = yaml.safe_load((ROT / "packages/vp_prisstyrning.yaml").read_text(encoding="utf-8"))
    T_PLAN = mall(cfg, "plan")
    env = ny_env()
    today = datetime.datetime(2026, 12, 20, tzinfo=TZ)
    env.globals["today_at"] = lambda: today
    h0 = int(today.timestamp() // 3600)
    antal = 0
    for seed in range(1, 31):
        rnd = random.Random(seed)
        for n in ("3", "4", "6", "8"):
            inp = {"input_number.vp_antal_dyra": n, "input_number.vp_max_dyra_i_rad": "3",
                   "input_number.vp_min_dyra_i_rad": "2", "input_number.vp_forvarm_timmar": "2",
                   "input_number.vp_vv_billiga": "3", "input_number.vp_dyr_marginal": "5",
                   "input_number.vp_forvarm_marginal": "15",
                   "input_number.vp_aterhamtning_krav": "0"}   # testa blocklängd isolerat
            env.globals["states"] = lambda e, inp=inp: inp.get(e, "unknown")
            pr = [{"ts": h0 + i, "p": round(2.2 + rnd.uniform(-0.4, 0.4), 3)} for i in range(-10, 48)]
            plan = eval(env.from_string(T_PLAN).render(priser=pr))
            dyr = sorted(p["ts"] for p in plan if p["lage"] == "dyr")
            # sammanhängande block
            block, cur = [], []
            for ts in dyr:
                if cur and ts != cur[-1] + 1:
                    block.append(cur); cur = []
                cur.append(ts)
            if cur:
                block.append(cur)
            for b in block:
                antal += 1
                if len(b) < 2 and b[0] not in (h0 - 10, h0 + 47):   # kanter i datat undantas
                    FEL.append(f"Blocklängd seed {seed} N={n}: ensam dyr timme {b[0] - h0}")
                if b is not block[0] and b[0] - block[block.index(b) - 1][-1] < 3:
                    FEL.append(f"Blocklängd seed {seed} N={n}: under 2 h vila före {b[0] - h0}")
                if len(b) > 3:
                    FEL.append(f"Blocklängd seed {seed} N={n}: block {len(b)} h > max 3")
    print(f"[blocklängd] {antal} dyra block kontrollerade")


if __name__ == "__main__":
    test_syntax()
    test_simulering()
    test_styrbeslut()
    test_blocklangd()
    test_aterhamtning_vv()
    test_vader()
    test_sommartid()
    test_min_prisskillnad()
    test_basta_block()
    test_facit()
    if FEL:
        print("\nFEL:")
        for f in FEL:
            print(" -", f)
        sys.exit(1)
    print("\nAlla tester OK")
