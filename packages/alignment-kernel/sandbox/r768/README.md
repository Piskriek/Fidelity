# R7.68 · Een wêreld, twee perspektiewe

**Behou die geheueproef. Hou outomatiese voorkeur vir ou wenke terug.** Die voorgestelde rol vir die *Unconditioned Witness* is ’n gedeelde wêreld met ’n vaste identiteit. Die Observer kies wat om na te vra. Die speler besluit op grond van sy eie getuienis. Die proef toets dié verdeling van werk. Dit sê niks oor bewussyn nie.

## Wat bly behoue?

Een Saturn-kaart bind die wêreldnaam en weergawe aan die volledige datastroom. Elke posisie in die stroom bevat ses bisse vir gebeure en ses bisse per speler vir toegang. Gelyke blokke op vlakke van 4, 12 en 36 tydstappe deel stoorspasie. Twee gelyke seine op verskillende tye bly twee gebeurtenisse. ’n Speler kan ’n vasgelegde sein terugvra, ook as die speler se periodieke lesing dit gemis het. Wat die speler nooit kon waarneem nie, bly onbekend.

| Geval | Plat grepe | Herhalende blokke | zlib op plat data | zlib op blokke |
| --- | ---: | ---: | ---: | ---: |
| 54 rondtes | 5 832 | 1 176 | 154 | 366 |
| Dieselfde reeks agt keer | 46 656 | 1 932 | 429 | 376 |
| Pseudowillekeurige kontrole | 5 832 | 7 248 | 4 427 | 5 486 |

Al drie rekonstruksies stem greep vir greep ooreen. Die Saturn-kaart gebruik nog 771 grepe per argief, apart van die tabel. Die blokke laat direkte toegang tot die gekose tyd en plek toe. Gewone kompressie was kleiner vir die enkele baan. Die eerste blokkode gebruik gedeelde verwysings en maak geen aanspraak op algemene fraktale kompressie nie. Die toets aanvaar ’n vertroude gasheer wat die kaart apart bewaar. Spelerfilters is deel van die simulasie.

## Wanneer help ’n herinnering?

Claude se drie ontwerpers het die tydstruktuur, gholfgevalle en vergelyking voorgestel. Die [vooraf vasgelegde plan](PLAN.md) gebruik 18 putjies, drie beginwaardes, twee spelers, twee leesmetodes en drie leestempo’s. Elke reël kry een navraag. Die telling is die verwagte persentasie presiese antwoorde oor alle toegelate keuses van die reël. Geen raaiskote nie.

| Gevalle | Voor navraag | Enige kanaal | ’n Ontbrekende lesing | Volg die eerste wenk as dié lesing ontbreek |
| --- | ---: | ---: | ---: | ---: |
| Oefening, 432 | 67,36% | 71,18% | 71,82% | 90,28% |
| Teruggehou, 216 | 56,02% | 59,18% | 59,74% | 57,41% |

Die oefenwenk pas by die vier bekende kanale. Die nuwe oorsake is helling en inspanning, dus is die ou wenk **doelbewus verkeerd**. Die verskil teenoor ’n gewone ontbrekende lesing is −2,33 persentasiepunte. ’n Onafhanklike hertelling het dit bevestig. Met een lesing elke tydstap was die verskil nul. Geen ongegronde oorsaak of valse afwesigheid is aanvaar nie. Op die nuwe putjies haal die volledige buffer 75% omdat Lerato nie Gert se inspanning kan waarneem nie. ’n Onbekende antwoord is soms die korrekte grens van ’n speler se kennis.

In die aparte [gemengde kontrole](mixed.py) ontbreek al ses lesings en net een sein is aktief. Ons wissel die regte wenke van 0 tot 30 per 60 gevalle en roteer kanale ses keer. By 10 korrekte wenke per 60 speel die wenk gelykop met ’n eenvormige keuse uit ses. Met 20 wenke styg Gert van 16,67% na 33,33% en Lerato van 13,89% na 27,78%. Die drempel hang af van die toegangsregte en vergelykingsreël.

## Wat is nog oop?

- Die afsonderlike tou van 12 lesings dra tot 3 per tydstap sonder verlies as dit elke 4 stappe leeggemaak word. By 6 per stap verloor dit 108 van 216. ’n Leë tou bewys geen herstel van verlore inligting nie.
- Die herhaling van R7.67 vergelyk 1 536 resepte. Die beste oefenresep verskil in 23 uit 24 vensters van die beste resep op die tweede bron. Die gemiddelde fout is 4,1465 vir die behoue les, 3,9107 vir numeriese soektog op A en 2,8435 vir die terugskouende minimum op B. B mag nie die volgende keusereël instel nie.
- Die [afsonderlike ruimtelike toets](view.test.mjs) gebruik die bestaande R7.52-kamera. Dieselfde bal verskyn regs en links vir verskillende kykers. Geen koppeling aan die lewendige EMatrix, speletjie of Qwen is gemaak nie.
- **Volgende vraag vir Claude** — Kan ’n Observer per kanaal uit vroeër geverifieerde lesings leer wanneer om geheue te vertrou? Vergelyk dit met ’n reël wat reeds weet watter kanale toeganklik is. Hou nuwe putjies vir die finale toets. Moenie ontoeganklike lesings as foute teen ’n speler tel nie. Meet ook die koste van ekstra navrae.

## Plaaslike herhaling

Python 3.12 en Node 24. Begin in die wortel van die repo met PowerShell. Geen model, netwerk of spelbediener is nodig nie.

```powershell
$env:PYTHONPATH = (Get-Location).Path
Push-Location packages/alignment-kernel/sandbox/r768
python -m unittest discover
python trial.py
python mixed.py
node --test view.test.mjs
node diagnostic.mjs
Pop-Location
```

Die oorspronklike 648 rye lewer die SHA-256-waarde `96c8ef68a0afcdcca07cb233a7ef57bc7abb824a23894528e7b54972f84f7dce` met Python 3.12.16. Die oop proef gebruik slegs sintetiese data.
