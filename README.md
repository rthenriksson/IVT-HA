# IVT-HA

Prisstyrning, uppföljning och instrumentpanel för en **IVT/Bosch luft/vatten-värmepump** i
Home Assistant, via **EMS-ESP** (MQTT) och **Tibber**.

Allt är vanliga HA-paket (YAML) och inbyggda kort – inga custom components, inget från HACS.

```
Tibber ──► sensor.vp_elplan ──► sensor.vp_lage ──► automation VP prisstyrning ──► EMS-ESP ──► RC100 / värmepump
 (priser)   (plan + sparade      (läge denna       (börvärde, VV-läge,
             priser)              timme)             elpatron)
                                        └──► mätning: kostnad, pris mot snitt, COP, starter
```

## Innehåll

| Fil | Vad |
|---|---|
| `packages/vp_prisstyrning.yaml` | Hjälpare, plan, läge, styrautomation, larm |
| `packages/vp_matning.yaml` | Energi per läge, kostnad, pris mot snitt, COP per dygn, övervakning av kompressorstarter |
| `dashboard/vp_dashboard.yaml` | Instrumentpanel "Värmepump" (Översikt, Inställningar, Uppföljning, Pump) |
| `tests/test_vp.py` | Syntax, simulering av planlogiken och test av styrbeslut – körs utan HA |
| `docs/pumpinstallningar.md` | Pumpens inställningar, mätvärden och planerade tester |
| `docs/felsokning.md` | Kända fallgropar och hur de löstes |
| `CHANGELOG.md` | Versionshistorik |

## Förutsättningar

| | Version / krav |
|---|---|
| Home Assistant | 2026.12.2 eller senare (Container/Docker fungerar) |
| EMS-ESP | 3.8.x, MQTT discovery på, *inte* i read-only-läge |
| Tibber | Den **inbyggda** integrationen (`tibber.get_prices`) – inte `tibber_prices` |
| Pump | IVT/Bosch med RC100, VK1 i läge **Manuell**, väderkompenserad med rumspåverkan |

Entiteter från EMS-ESP som används (standardnamn):
`number.thermostat_hc1_manualtemp`, `sensor.thermostat_hc1_currtemp`, `select.thermostat_dhw_mode`,
`switch.boiler_auxheateroff`, `sensor.boiler_outdoortemp`, `sensor.boiler_hpcurrpower`,
`sensor.boiler_hpcompspd`, `sensor.boiler_hpactivity`, `sensor.boiler_totalcompstarts`, `sensor.boiler_nrgsuppheating`,
`sensor.boiler_nrgconscompheating`, `sensor.boiler_dhw_nrgsupp`, `sensor.boiler_dhw_nrgconscomp`,
`sensor.boiler_auxelecheatnrgconstotal` m.fl. (se filerna).

## Installation

1. `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
2. Kopiera `packages/*.yaml` till `/config/packages/`.
3. Utvecklarverktyg → YAML → **Kontrollera konfiguration**, sedan **full omstart**
   (utility_meter/statistics/integration laddas inte om med "Ladda om YAML").
4. Ställ in hjälparna (Inställningar → Hjälpare, sök "VP") enligt tabellen nedan.
   Nya `input_number` startar på sitt min-värde.
5. Instrumentpanel: ny panel från grunden → Redigera → ⋮ → Rå konfigurationsredigerare →
   klistra in `dashboard/vp_dashboard.yaml`.
6. Gå igenom [kontrollistan](#kontroll-efter-installation) och slå sedan på **VP prisstyrning aktiv**.

### Rekommenderade värden

| Hjälpare | Värde | Betydelse |
|---|---|---|
| VP bas rumstemp | 20 °C | Normalt börvärde |
| VP lägsta rumstemp (skydd) | 19,5 °C | Under detta sänks inget |
| VP sänkning dyra timmar | 1 K | Börvärde − 1 under dyra timmar |
| VP förvärmning höjning | 0 | Av. Gav ingen komfortvinst vid +2 °C men framledning 44 °C (22 dec). Prova 0,5 K när det är kallt |
| VP antal dyra timmar per dygn | 6 | Tak per prisdygn 14–14 – det egentliga filtret är marginalen nedan |
| VP max dyra timmar i rad | 2 | Därefter minst en normal timme |
| VP minst dyra timmar i rad | 2 | Ensam dyr timme förlängs med lika dyr granne eller blir normal |
| VP minsta prisskillnad | 20 öre | Dyrt block, förvärmning och VV-timmar kräver minst så stor skillnad i kr. 0 = av |
| VP krav prisfall efter dyrt block | 10 % | Delas med blockets längd (2 h → 5 %). Annars slopas blocket |
| VP dyr = över dygnssnitt med | 10 % | Platta dygn ger inga dyra timmar |
| VP förvärmningstimmar | 2 | Timmar före dyrt block |
| VP förvärm bara om billigare med | 15 % | Annars lönar det sig inte |
| VP varmvatten normalläge | Eko+ | Läget när priset varken är dyrt eller billigt (Eko+ 48 °C / Eko 50 °C) |
| VP varmvatten billigaste timmar | 3 | Komfort-läge dessa timmar |
| VP varmvatten bara om billigare än snitt med | 20 % | Komfort (56 °C) ger sämre COP – lönar sig bara vid stor prisskillnad |
| VP varmvatten lägsta tanktemp | 40 °C | Under detta används normalläget i dyra timmar i stället för Eko+. Med normalläge Eko+ gäller pumpens egen gräns (~36 °C) |
| VP kallt ute under | −5 °C | Under detta högst 2 dyra timmar i rad |
| VP ingen sänkning under utetemp | −15 °C | Inga dyra timmar alls |
| VP förvärm inför temperaturfall på | 5 K | Förvärm om snittet kommande 6 h är så mycket kallare (0 = av) |
| VP blockera eltillskott ned till utetemp | −5 °C | Under detta får elpatronen gå |
| VP kort körning under | 10 min | Loggas som kort körning |
| VP larm vid starter per timme över | 3 | Notis |

## Så fungerar det

**Priser.** `tibber.get_prices` ger bara idag och imorgon. Varje hämtning slås därför ihop med
tidigare hämtade priser, som sparas i attributet `priser` på `sensor.vp_elplan` (överlever
omstart). Kvartspriser räknas om till timmedel. Hämtning varje timme hh:02 samt 13:20 och 13:45.

**Väder.** Timprognos från första `weather`-entiteten (t.ex. Met.no) via `weather.get_forecasts`.
Prognosen börjar ofta på nästa timme, så hämtade timmar sparas i attributet `prognos`.
Utan prognos fungerar allt som tidigare (`vader_ok: false` på `sensor.vp_elplan`).

**Tid.** Varje timme identifieras med tidsstämpel (`ts` = hela timmar sedan 1970).
Klocktimme och prisdygn räknas i lokal tid, testat runt midnatt och båda tidsomställningarna.

**Prisdygn 14:00–14:00.** Morgondagens priser publiceras ~13, så när ett prisdygn börjar är det
helt känt. Ett ofullständigt (framtida) prisdygn jämförs preliminärt med de 24 senast kända
timmarna och räknas om när priserna kommer.

**Lägen per timme**
- `dyr` – bland de N dyraste i prisdygnet *och* minst X % över snittet. En längre följd
  kortas till de K sammanhängande timmar som **sparar mest** (2 när prognosen är under
  *kallt ute*), alltså där elen blir billigast direkt efteråt. Är priset högt och platt
  15–18 väljs därför 17–18, inte 15–16. Blocket får sluta en timme efter följden om den
  timmen kostar högst 5 % mindre. Resten prövas som egna block. Under *ingen sänkning* blir inga timmar dyra.
  En ensam dyr timme förlängs med den dyraste grannen om den kostar högst 5 % mindre och
  inte slår ihop två block; annars blir den normal (en timmes sänkning ger knappt effekt på
  radiatorer men kostar två skrivningar).
  **Före eller efter:** värmen som inte köps under blocket måste köpas en annan gång. Blocket
  behålls om *antingen* snittpriset lika många timmar efteråt (återhämtning) är minst
  *krav/längd* lägre (10 % → 1 h 10 %, 2 h 5 %, 3 h 3,3 %), *eller* någon av
  förvärmningstimmarna före är minst *förvärmmarginalen* (15 %) billigare – då förvärmer
  planen där. Idé från nordpool-spot-cutoff-optimizer (förvärmning → avstängning →
  återhämtning). Platta prisdygn ger därför inga dyra block alls – det är avsiktligt.
  Skillnaden måste dessutom vara minst *VP minsta prisskillnad* i öre: 50 % av nästan ingenting
  är fortfarande ingenting. Med förvärmning 0 räknas bara timmarna efter blocket.
- `forvarm` – någon av de F timmarna före en dyr timme, *om* den är minst Y % billigare än de dyra,
  **eller** när prognosen för kommande 6 h är minst *förvärm inför temperaturfall* grader kallare
  än nu och priset inte ligger över snittet.
- `normal` – övrigt.
- Varmvatten (`vv`) – de M billigaste timmarna i prisdygnet, och bara om de ligger minst
  V % under snittet. Annars normalläget.

**Styrning** (bara när *VP prisstyrning aktiv* är på; skriver bara vid ändring, ca 4–8 ggr/dygn)

| Läge | Börvärde (`manualtemp`) | Varmvatten* | Elpatron** |
|---|---|---|---|
| normal | bas | normalläge (Komfort om VV-timme) | tillåten |
| forvarm | bas + höjning | normalläge (Komfort om VV-timme) | tillåten |
| dyr | bas − sänkning (om rum ≥ min) | Eko+ (normalläge om tanken < lägsta) | blockerad om ute > gräns |
| okand (inga priser) | bas | normalläge | tillåten |

\* om *VP styr varmvatten* är på. \*\* om *VP blockera eltillskott* är på.
Varje ändring loggas i loggboken med läge, pris och rumstemp.

Ändra grundtemperaturen via **VP bas rumstemp** – ändras börvärdet direkt på pumpen skriver
automationen tillbaka det inom 15 min.

## Uppföljning

- **Pris mot snitt** (tidigare "besparing", id `sensor.vp_besparing*`) = kWh × prisdygnets
  snitt − kWh × timpris. Plus = billigare än snittet, minus = dyrare. Visar hur förbrukningen ligger mot
  priset, **inte** styrningens effekt: den blir plus även när styrningen inte gör något.
  Styrningens effekt kräver ett A/B-test.
- **COP per dygn** ur pumpens egna räknare (hela kWh → ±5 % per dygn; titta på flera dygn och
  jämför vid samma utetemp). Dygnsvärdet sparas 23:59:50 tillsammans med utetemp,
  tempdiff, designtemp, offset och antal starter.
- **Energi per läge** (kWh/dygn och månad), **kompressorstarter**, **korta körningar** (loggas
  med orsak: värme/varmvatten/avfrostning) och notis vid många starter.

## Felsäkerhet

| Händelse | Beteende |
|---|---|
| EMS-ESP/MQTT borta | Inga skrivningar. Pumpen går på senast skrivna värden. Notis efter 15 min, synk direkt när kontakten är tillbaka |
| Tibber svarar inte | Planen fortsätter på sparade priser. Saknas priser för timmen: läge `okand` → grundläge, notis efter 30 min |
| Rumstemp saknas | Räknas som för kallt → ingen sänkning |
| Rummet för kallt i dyrt block | Sänkningen släpps vid min och återkommer först vid min + 0,3 °C |
| Varmvattnet sjunker | Under *VP varmvatten lägsta tanktemp* används normalläget i stället för Eko+. Styrningen väljer aldrig läge "av", så pumpens egen laddning fungerar alltid. Notis om tanken ligger 5 °C under gränsen i 20 min |
| Tanktemp saknas | Räknas som låg → normalläget |
| HA nere | Pumpen går på senast skrivna värden (värsta fall 1 °C lägre börvärde tills HA är tillbaka) |
| Prisstyrningen slås av | Det automationen styrt återställs (börvärde = bas, VV = normalläge, elpatron tillåten), även om EMS-ESP var borta just då. Det den inte styrt rörs inte |

## Kontroll efter installation

- [ ] `sensor.vp_elplan` = 34 (före ~13:20) eller 58, attribut `tibber_ok: true`
- [ ] Attributet `priser` innehåller tal
- [ ] `sensor.vp_lage` stämmer med planen i panelen för innevarande timme
- [ ] Under nästa dyra timme: `manualtemp` → 19 °C och loggboksrad "VP prisstyrning: börvärde 19.0 °C …"
- [ ] `sensor.vp_raknare_dygnsstart` har siffror i attributen
- [ ] `sensor.vp_kostnad_faktisk`/`referens` får värden efter första hela timmen

## Tester

```bash
pip install pyyaml jinja2
python tests/test_vp.py

pip install pytest-homeassistant-custom-component
pytest tests/test_ha.py
```

`test_ha.py` kör automationen i en riktig Home Assistant med låtsad pump, Tibber och väder.

Körs automatiskt i GitHub Actions vid varje push/PR. Simuleringen kör planlogiken timme för
timme i tre dygn för fem prisprofiler (kvartspriser, Tibbers publiceringstid, Tibber-avbrott)
och jämför med ett facit där alla priser är kända.

## Kända begränsningar

- Första dygnet efter installation saknas sparade priser från dagen före → förmiddagens
  beslut kan avvika. Därefter korrekt.
- Simuleringens facit använder samma planlogik. Den hittar saknade data, inte tankefel –
  reglerna testas i stället med egna fall.
- *Pris mot snitt* fångar inte ändrad total förbrukning (se COP/kWh vid samma utetemp).
- Kompressorenergi integreras från `hpcurrpower` (bara kompressorn, inte cirkulationspumpar
  eller elpatron).

## Nästa steg

Se [docs/pumpinstallningar.md](docs/pumpinstallningar.md#plan).
