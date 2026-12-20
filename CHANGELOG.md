# Changelog

## v2.2 – 2026-12-20
- Minsta blocklängd för dyra timmar (ny hjälpare *VP minst dyra timmar i rad*, 2):
  ensam dyr timme förlängs med den dyraste grannen om den är högst 5 % billigare och inte
  slår ihop två block, annars blir den normal.
- Rekommenderat *VP antal dyra timmar per dygn* ändrat 3 → 6. Marginalen över snittet (10 %)
  är det egentliga filtret; med 3 föll ena av två lika dyra toppar bort.
- Test: 30 slumpade prisprofiler × 4 värden på N – inga ensamma dyra timmar, inga block > 3 h.

## v2.1 – 2026-12-20
- Varmvattenskydd: ny hjälpare *VP varmvatten lägsta tanktemp* (40 °C). Under den används
  aldrig Eko+ under dyra timmar; saknad tanktemp räknas som låg. Omvärdering direkt när
  tanken sjunker under gränsen.
- Notis *Varmvattnet är lågt* när tanken legat 5 °C under gränsen i 20 min; stängs automatiskt.
- Instrumentpanel: reglage för gränsen, varning på Översikt under 35 °C, automationen i listan.
- Två nya styrtester (låg tank, tanktemp saknas).

## v2.0.1 – 2026-12-20
- Instrumentpanel: COP-mätarna visas bara när värdet är ett tal. Innan dess visas en grå ruta
  ("väntar på 3 kWh" / "sparas 23:59") i stället för felet "Entitet är icke-numerisk".

## v2.0 – 2026-12-20

Första versionen i repot. Ersätter de iterativa v1-filerna.

### Prisstyrning (`packages/vp_prisstyrning.yaml`)
- Timmar identifieras med tidsstämpel i stället för index från midnatt (midnatt/sommartid).
- Hämtade priser sparas och slås ihop – Tibber ger bara idag+imorgon, prisdygnet 14–14
  behöver gårdagens eftermiddag.
- Prisdygn 14–14; ofullständigt prisdygn jämförs preliminärt med de 24 senast kända timmarna.
- Extra hämtning 13:20 och 13:45 för morgondagens priser.
- Förvärmning bara om timmen är minst 15 % billigare än kommande dyra timmar.
- Standard: 3 dyra timmar per dygn (= max i rad, ingen avklippt fjärde timme).
- Inga skrivningar när EMS-ESP är otillgänglig; synk direkt vid återkomst.
- Saknad rumstemp räknas som för kallt (ingen sänkning).
- Loggboksrad för varje ändring av börvärde/VV-läge.
- Notiser: EMS-ESP borta 15 min, inga priser 30 min.
- Ändring av bas/sänkning/höjning slår igenom direkt.

### Mätning (`packages/vp_matning.yaml`)
- Kostnad faktisk/referens och besparing (dag/månad).
- COP värme/VV/system per dygn ur pumpens egna räknare via ögonblicksbild vid midnatt
  (ersätter utility_meter-varianten).
- Energi per läge, kompressorstarter, korta körningar med orsak, notis vid många starter.
- Utility meter-namn satta så att entitets-id matchar befintliga.

### Instrumentpanel (`dashboard/vp_dashboard.yaml`)
- Fyra flikar: Översikt, Inställningar, Uppföljning, Pump. Bara inbyggda kort.
- Färgschema grön/orange/röd/blå, statusmärken, +/−-reglage, COP-mätare, varningar vid fel.

### Tester (`tests/test_vp.py`)
- Syntax, simulering 3 dygn × 5 prisprofiler mot facit, styrbeslut för kantfall.

## v1 – 2026-12-19 (ej i repot)
Iterativ utveckling: kalenderdygn → rullande fönster → prisdygn 13–13 → 14–14,
utility_meter-baserad COP, första instrumentpanelen.
