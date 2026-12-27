# Felsökning och lärdomar

Saker som stötts på under uppbyggnaden – värda att kolla först.

## Planen / läget

| Symptom | Orsak | Åtgärd |
|---|---|---|
| `VP läge` blir aldrig `dyr` på förmiddagen | Prisdygnet 14–14 saknar gårdagens timmar (Tibber ger bara idag+imorgon) | Fixat i v2: priser sparas i `sensor.vp_elplan` → `priser`. Första dygnet efter installation kan avvika |
| `VP läge` = `okand` | Ingen plan för timmen | Kolla `tibber_ok` på `sensor.vp_elplan`; kör `tibber.get_prices` i Utvecklarverktyg → Åtgärder |
| `VP elplan` = 0 | Hämtningen misslyckades och inga sparade priser | Som ovan |
| Planen ändras inte efter byte av fil | Triggerbaserad mallsensor återställer gammalt värde vid omladdning | Ändra valfri VP-hjälpare fram och tillbaka, eller starta om |
| Fel timme direkt efter midnatt (v1) | Index räknades från midnatt | Fixat i v2 (tidsstämplar) |

## Styrningen

| Symptom | Kontroll |
|---|---|
| Börvärdet ändras inte | 1) `VP prisstyrning aktiv` på? 2) Automation → Spår vid timbytet 3) Loggbok för `number.thermostat_hc1_manualtemp` 4) Ändra börvärdet manuellt i HA – hoppar det tillbaka är EMS-ESP i read-only (Settings → Application) |
| Börvärdet hoppar tillbaka efter manuell ändring | Avsiktligt när styrningen är på – ändra `VP bas rumstemp` i stället |
| Ingen sänkning trots `dyr` | Rumstemp under `VP lägsta rumstemp` (loggboken säger "för kallt – ingen sänkning") |

## Mätningen

| Symptom | Orsak | Åtgärd |
|---|---|---|
| Nya utility_meter-sensorer saknas | utility_meter/statistics/integration laddas inte om | Full omstart av HA |
| Entitets-id avviker från filen | HA behåller id från första registreringen (unique_id) | Låt det vara eller byt id i entitetsinställningarna |
| COP `okänd` | Kräver ≥ 3 kWh in sedan dygnsstart | Vänta; kolla `sensor.vp_raknare_dygnsstart` |
| *Pris mot snitt* är negativt | Pumpen har gått mer på el som är dyrare än snittet | Inte ett fel – se README "Uppföljning" |
| *Pris mot snitt* är 0 första timmen | Första körningen sparar bara startpunkt | Normalt |
| Starter 1 h/24 h och gångtid står på 0 | `binary_sensor.boiler_hpcompon` slår aldrig om på denna IVT | Fixat i v2.5: egen `binary_sensor.vp_kompressor_gar` (varvtal > 0) |

## Home Assistant i Docker

- Uppdatering: ändra taggen i `docker-compose.yml` → `docker compose pull && docker compose up -d`.
- Filer i `/srv/homeassistant` ägs av root – radera/redigera via `sudo` eller File editor i HA.
- Säkerhetskopia innan uppdatering: `sudo tar -czf ~/ha-backup-DATUM.tar.gz --exclude=homeassistant/backups -C /srv homeassistant`
  (`pigz` går 3–4 ggr snabbare på RK3399: `tar -I pigz ...`).
- HA 2026.12.2 krävs (säkerhetsuppdatering för orjson; Link stängs av för äldre).
