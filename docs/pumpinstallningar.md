# Pumpinställningar och mätvärden

Underlag från EMS-ESP-entiteterna 2026-12-19. Används för att följa vad som ändrats och varför.

## Anläggning

- IVT/Bosch luft/vatten, RC100 med RF-rumsgivare, EMS-ESP 3.8.6 (EMS-buss via MQTT till HA)
- Hus byggt 1973, trä och sten, **radiatorer**, byggnadstyp *Medel*
- Extern cirkulationspump med manuell hastighetsratt (placering/modell ej dokumenterad ännu)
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

Cirkulationspumpen (`hpcircspd`) ligger stadigt på ~10 % vid värmedrift och går upp mot
100 % vid varmvattenladdning → stor marginal för högre flöde.

## Rekommendationer

I prioritetsordning. Gör **en ändring i taget**, följ COP några dygn vid jämförbar utetemp.

| # | Ändring | Från → till | Skäl | Status |
|---|---|---|---|---|
| 1 | Temperaturskillnad värme | 8 → 7 → 6 K | Lägre framledning för samma värme, ~2–3 % COP/grad. Pumpen har marginal (10 %) | Planerad |
| 2 | Värmekurva | design 57 / offset −2 → design 55 / offset 0, sedan −1 °C/vecka | Renare kurva, lägre framledning så länge RC100 håller 20 °C | Planerad |
| 3 | Varmvatten normalläge | Eko → Eko+ (48 °C) om det räcker | Lägre VV-temp ger högre COP | Testa |
| 4 | Desinfektionstemp | 65 → 60 °C | 60 °C räcker, mindre elpatron | Föreslagen |
| 5 | Engångsladdning | 62 → 55 °C | Undvik elpatron vid manuell laddning | Föreslagen |
| 6 | Dämpning utetemp | av → på | Utnyttjar husets tröghet | Föreslagen |
| 7 | Max framledning | 75 → 60 °C | Begränsar elpatron vid snabbuppvärmning | Föreslagen |
| – | Extern cirkulationspump | lägsta steg som ger varma radiatorer | Låter värmepumpen styra flödet | Utreds (placering, ev. ackumulatortank) |
| – | Tyst drift nattetid (auto) | av → auto | Ofta något bättre COP milda nätter | Valfritt |

## Plan

1. **Vecka 1 (20–27 dec):** prisstyrning på, VV-styrning av, tempdiff 8 K → jämförelsevärden.
2. **~23 dec:** tempdiff 7 K.
3. **Vecka 2:** slå på VP styr varmvatten (största besparingspotentialen).
4. Därefter: värmekurvan (rek. 2), sedan VV-temperaturer (3–5).
5. Senare: baslinje kWh per graddag för att mäta total förbrukning, inte bara tidsförflyttning.

## Logg

| Datum | Ändring | Resultat |
|---|---|---|
| 2026-12-19 | Prisstyrning v1 installerad | Planlogik itererad, se CHANGELOG |
| 2026-12-20 | Prisstyrning v2, mätning, instrumentpanel | – |
