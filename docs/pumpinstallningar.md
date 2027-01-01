# Pumpinställningar och mätvärden

Underlag från EMS-ESP-entiteterna 2026-12-19. Används för att följa vad som ändrats och varför.

## Anläggning

- IVT/Bosch luft/vatten, RC100 med RF-rumsgivare, EMS-ESP 3.8.6 (EMS-buss via MQTT till HA)
- Hus byggt 1973, trä och sten, **radiatorer**, byggnadstyp *Medel*
- Radiatorpump med manuell hastighetsratt. **Ingen buffert eller separator** mellan innedel och
  radiatorer, så den pumpen driver troligen flödet även genom innedelen
- Ingen effekttariff

## Utgångsläge 2026-12-19

| Inställning | Entitet | Värde |
|---|---|---|
| VK1 kontrolläge | `select.thermostat_hc1_controlmode` | Väderkompenserad |
| VK1 läge | `select.thermostat_hc1_mode` | Manuell (krävs för styrningen) |
| Rumsbörvärde | `number.thermostat_hc1_manualtemp` | 20 °C |
| Komforttemp | `number.thermostat_hc1_comforttemp` | 21 °C |
| Rumspåverkan / faktor | `roominfluence` / `roominflfactor` | 5 °C / 4 |
| Designtemperatur | `number.thermostat_hc1_designtemp` | 57 °C |
| Parallellförskjutning | `number.thermostat_hc1_offsettemp` | −2 |
| Max framledning | `number.thermostat_hc1_maxflowtemp` | 75 °C |
| Temperaturskillnad värme | `number.boiler_tempdiffheat` | 8 K |
| Dämpning utetemp | `switch.thermostat_damping` | av |
| VV-läge | `select.thermostat_dhw_mode` | Eko |
| VV stopp Eko / Komfort / Eko+ | `dhw_ecooff` / `dhw_comfoff` / `dhw_ecoplusoff` | 50 / 56 / 48 °C |
| Desinfektion | `number.boiler_dhw_disinfectiontemp` | 65 °C, måndagar |
| Engångsladdning | `number.boiler_dhw_seltempsingle` | 62 °C |
| Elpatron läge | `select.boiler_auxheatrmode` | Eko |
| Tyst drift | `select.boiler_silentmode` | av |

## Nyckeltal (räknare sedan installation)

| | Värde |
|---|---|
| COP värme (96 049 / 30 396 kWh) | ≈ 3,2 |
| COP varmvatten (18 813 / 6 222 kWh) | ≈ 3,0 |
| Elpatron totalt | 1 072 kWh (≈ 765 värme, 299 VV) – liten andel |
| Kompressorstarter | 12 515 (9 059 värme, 3 456 VV) |
| Gångtid per värmestart | ≈ 100 min – ingen kortcykling |
| COP värme 19–20 dec (63 / 17 kWh, mild väderlek) | ≈ 3,7 |

Innedelens pump (`hpcircspd`) går ner till 1–7 % i värmedrift medan ΔT (TC3 − TC0) ligger kvar
på ~7 K (20 dec, +2 °C). Den bestämmer alltså inte flödet, och `tempdiffheat` gör liten eller
ingen skillnad.

**Börvärdet ger stort utslag:** 1 °C lägre börvärde sänkte framledningsmålet från ~32 till ~24 °C
(21 dec). En sänkning på 1 K räcker därför för att nästan stoppa pumpen, och en förvärmning på
1 K höjer framledningen lika mycket åt andra hållet.

## Rekommendationer

I prioritetsordning. Gör **en ändring i taget**, följ COP några dygn vid jämförbar utetemp.

| # | Ändring | Från → till | Skäl | Status |
|---|---|---|---|---|
| 1 | Värmekurva | 57/−2 → 53/0, sedan −1 °C/vecka | Lägre framledning så länge RC100 håller 20 °C och rumspåverkan är 0 | **Gjord 20 dec**, följs upp |
| 2 | Förvärmning höjning | 1 → 0,5 K | Se ovan, COP-förlusten äter annars prisvinsten | Föreslagen |
| 3 | Varmvatten normalläge | Eko → Eko+ (48 °C) | Lägre VV-temp ger högre COP | Eko+ aktivt 21 dec |
| 4 | Radiatorpumpens steg | – | Vrid upp ett steg om TC3 − TC0 är klart över 10 K i värmedrift | Kontrolleras vid minusgrader |
| 5 | Desinfektionstemp | 65 → 60 °C | Mindre elpatron. Behåll veckointervallet | Föreslagen |
| 6 | Engångsladdning | 62 → 55 °C | Undvik elpatron vid manuell laddning | Föreslagen |
| 7 | Dämpning utetemp | av → på | Utnyttjar husets tröghet | Föreslagen |
| 8 | Max framledning | 75 → 60 °C | Begränsar elpatron vid snabbuppvärmning | Föreslagen |
| – | Temperaturskillnad värme | 8 K | Struken: innedelens pump bestämmer inte flödet | Struken |
| – | Tyst drift nattetid | av | Behåll av: begränsar effekten när elen är billigast | Struken |

## Plan

1. **Nu:** kurva 53/0, sänkning 1 K, förvärmning 0,5 K, VV-styrning av. Låt logiken vara.
2. **Vid minusgrader:** kontrollera rumstemp, `curroominfl` och TC3 − TC0.
3. **Efter en vecka:** prova kurva 52 om rummet håller 20 °C.
4. **A/B-test** av prisstyrningen (varannan dag) med effektivt elpris och kWh per graddag.

## Logg

| Datum | Ändring | Resultat |
|---|---|---|
| 2026-12-19 | Prisstyrning v1 installerad | Planlogik itererad, se CHANGELOG |
| 2026-12-20 | Prisstyrning v2, mätning, instrumentpanel | – |
| 2026-12-20 | Värmekurva 57/−2 → 53/0 | Följs upp |
| 2026-12-21 | Första dyra blocket, kl. 17–19 (börvärde 19 °C) | Rum 20,2 → 19,9 °C, framledningsmål ~32 → ~24 °C, ute +2 °C |
| 2026-12-22 | Block 08–10 med förvärmning +0,5 K | Rum 20,2 → 19,9 °C, samma som utan. Framledning 44 °C → förvärmning satt till 0 |
| 2026-12-22 | Block 16–19 (3 h) | Rum ner till 19,4 °C, men varmvatten före och efter samt öppen dörr. Max i rad satt till 2 |
| 2026-12-31 | Block 18–20, första med nya urvalet | Rum 20,0 → 19,7 °C, åter 19,9 vid 22. Omstart 20:30, framledning 41,5 °C. Extra start 23:00 av ensam VV-timme |
