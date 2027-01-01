# Changelog

## v2.13 – 2027-01-01
- **Varmvatten laddas i en sammanhängande period** per prisdygn. Förut valdes de billigaste timmarna
  var för sig; natten till 1 jan blev det 23 samt 04–05 och en extra kompressorstart.
- Rekommendation *VP varmvatten billigaste timmar*: 3 → 2. Laddningen tog under 40 min.

## v2.12.1 – 2026-12-29
- Panel: *Nästa* på Översikt skriver "imorgon" när bytet sker nästa dygn.

## v2.12 – 2026-12-29
- **Elförbrukning per dygn** på Uppföljning: egen kurva under COP och ovanför utetemp, stapelgraf för
  de senaste 14 dygnen, förbrukning idag och fördelning på värme, varmvatten och elpatron.
- Nya sensorer *VP elförbrukning idag* och *VP elförbrukning dygn* (sparas 23:59:50), från pumpens
  egen totalräknare. Styrningen är oförändrad.

## v2.11 – 2026-12-28
- **Enklare och bättre blockval:** alla tänkbara block provas, och det som sparar mest väljs först.
  Ersätter stegen "N dyraste → korta → förläng → godkänn". *VP antal dyra timmar* är nu bara ett tak.
- **Minst 2 normala timmar mellan två block**, så att pumpen får en ordentlig körning och värmen
  verkligen köps igen till det pris som besparingen räknas på.
- Marginalen över snittet gäller blockets genomsnitt. **Rekommendation 10 → 5 %.**
- 800 simulerade dygn mot v2.10: 12 % större prisskillnad per dygn, bättre 404, sämre 7.
- **Planen räknas även utan väder.** Förut stannade den om väderintegrationen saknades.
- Panel: förslaget för *Max i rad* är 2 och för *Dyr över snitt* 5 %.
- Nytt facit i ren Python jämförs med mallen för 300 slumpade dygn, och planen testas över midnatt.

## v2.10 – 2026-12-28
- **Bästa block i stället för dyraste:** när en dyr period är längre än *max i rad* väljs timmarna
  som sparar mest, dvs. där elen blir billigast efteråt. Tidigare valdes de dyraste, och blocket
  slopades om timmarna direkt efter var lika dyra (29 dec: 15–18 kostade 0,94–0,97 kr).
- 1 000 simulerade dygn med max 2 i rad: bättre 669, lika 331, sämre 0.
- Simuleringen testar nu även de rekommenderade inställningarna.

## v2.9 – 2026-12-27
- Ny **VP minsta prisskillnad** (20 öre): dyra block, förvärmning och varmvattentimmar kräver nu
  en minsta skillnad i kronor, inte bara i procent. Dagar med el för 0,17–0,26 kr sänktes
  värmen annars för några ören.
- Med *VP förvärmning höjning* = 0 visas ingen förvärmning, och ett dyrt block godkänns bara om
  timmarna efter är billigare.
- Rekommendationer: förvärmning 0 och max 2 dyra timmar i rad, efter mätningarna 22 dec.
- Panel: texten om morgondagens priser låg inne i plantabellen.

## v2.8 – 2026-12-27
- *VP besparing* heter nu **VP pris mot snitt**. Värdet visar om pumpen gått på billigare eller
  dyrare el än dygnets snitt, inte vad styrningen sparar. Entitets-id är oförändrade, så
  historik och egna kort påverkas inte.
- Panel: ny rubrik och förklaring. Kostnadsdiagrammets serier heter *Verklig kostnad* och
  *Till snittpris* i stället för *Med/Utan styrning*, som var lika missvisande.

## v2.7 – 2026-12-21
- **Köldskydd och kylförvärmning:** prognosen börjar ofta på nästa timme, så innevarande timme
  saknade utetemp. Då kunde värmen sänkas trots −18 °C, och förvärmning inför kyla uteblev.
  Hämtade prognostimmar sparas nu.
- **Avslagen styrning återställer alltid:** slogs den av medan EMS-ESP var borta låg det sänkta
  börvärdet kvar. Tre interna hjälpare (*VP internt – …*) minns vad som ska återställas.
- **Eget varmvattenläge respekteras:** ny *VP varmvatten normalläge* (Eko+/Eko). Det automationen
  inte har styrt rörs inte när styrningen slås av.
- **Rumsskydd med hysteres:** släpper vid min, sänker igen först vid min + 0,3 °C. Reagerar direkt.
- **Sommartid:** rätt klocktimme och prisdygn på omställningsdygnen.
- Rekommenderad förvärmning 1 → 0,5 K.
- Nya tester i riktig Home Assistant (`tests/test_ha.py`), även i GitHub Actions.
- Dokumentation: värmekurva 53/0, flödet utrett, ΔT och tyst drift strukna.

## v2.6 – 2026-12-21
- Ett dyrt block godkänns nu också om värmen kan köpas **före** blocket: någon av
  förvärmningstimmarna är minst förvärmmarginalen (15 %) billigare än blockets snitt.
  Tidigare krävdes alltid att timmarna **efter** var billigare, så t.ex. en morgontopp
  08–09 med lika dyrt efteråt men billigt kl. 06 föll bort. Nu blir det förvärm 06,
  dyrt 08–09.
- Test: nytt fall (billigt före, lika dyrt efter); fallet "slopas" kräver nu dyrt både
  före och efter.

## v2.5 – 2026-12-21
- Ny `binary_sensor.vp_kompressor_gar` (kompressorvarvtal > 0, fördröjt av 90 s).
  `binary_sensor.boiler_hpcompon` slår aldrig om på denna pump, så starter 1 h/24 h,
  gångtid och korta körningar stod på 0. Pumpens egen räknare (starter per dygn) påverkades inte.
- Korta körningar loggar orsak från pumpens aktivitet (`sensor.boiler_hpactivity`) under
  körningen i stället för ventillägen när den stannat.
- Panel och README pekar på den nya sensorn.

## v2.4 – 2026-12-20
- **Väderprognos** (första weather-entiteten, timprognos):
  - under *VP kallt ute* (−5 °C) högst 2 dyra timmar i rad,
  - under *VP ingen sänkning under utetemp* (−15 °C) inga dyra timmar,
  - förvärmning när snittet kommande 6 h är minst *VP förvärm inför temperaturfall* (5 K)
    kallare än nu och priset inte är över snittet.
  Utan prognos fungerar allt som tidigare; `vader_ok` på `sensor.vp_elplan`.
- **Max i rad väljer de dyraste timmarna:** en för lång följd kortas till det dyraste
  sammanhängande fönstret (tidigare de första K timmarna, vilket kunde behålla en billigare
  timme och släppa en dyrare). Resten prövas som egna block.
- Panel: väderreglage, prognosstatus och kolumnen *Ute* i plantabellen.
- Test: 6 nya väderfall; testerna hittar mallarna på namn i stället för position.

## v2.3 – 2026-12-20
- **Återhämtningskrav:** ett dyrt block behålls bara om snittpriset lika många timmar efter
  blocket är minst *VP krav prisfall efter dyrt block* (10 %) / blockets längd lägre.
  Värmen tas annars igen till nästan samma pris och sänkningen ger bara sämre komfort.
- **Lönsamhetskrav varmvatten:** VV-timmar (Komfort 56 °C) bara när priset är minst
  *VP varmvatten bara om billigare än snitt med* (20 %) under snittet; högre tanktemp ger
  sämre COP som annars äter upp prisvinsten.
- Två nya hjälpare med reglage i panelen.
- Test: 4 nya fall (block med/utan prisfall efteråt, platt/djup natt för VV).
- Innehåller även v2.2 (minsta blocklängd), som mergades till grenen för #3 efter att #3
  redan gått in i main och därför aldrig nådde main.
- `.gitignore` för Python-cache.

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
