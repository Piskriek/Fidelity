# Syferbaan 53 · Een setperk, twee getuies

[Proefplan](PLAN.md) · [Meting](../../../../docs/R7.53-SOL-REPORT.md)

**[reading]** Die tweeling is hier ’n rekonstruksie van een klein speltoestand. Die gasheer besit die klok, die drie liggame en die skerm. Geen inwoner hoef ’n beeld te ontvang om op iemand te reageer nie. ’n Mens kan dieselfde oomblik met ’n ander kamera of meer detail bekyk.

- `green.mjs` bereken sig vanaf elke inwoner se posisie en rigting. Een lyn loop van die oog na die ander se gesig op 1,55 m. Die geslote skerm sny die lyn af. Die ander twee liggame, bome en geboue is nie verdere versperrings nie. Die vaste plekke bepaal die geldige siglyne.
- `respond` kry net sigbare gebare, relatiewe sentimeters en ’n merker vir gister. Albei reageer op dieselfde toestand. ’n Tweede reaksie kan ’n kopknik wees. Die gasheer sluit dan die ronde. Alleen iemand wat self op die speler se handgebaar reageer, onthou dit.
- `town.mjs` is die opsionele plaaslike koppeling aan twee afsonderlike living-town-joernale. Die blaaier gebruik die klein verwysingsgeheue van die huidige sessie. Geen rekening, berging oor herlaai of aangeleerde gedrag is deel van die proef nie.
- `eyes.lua` gebruik die oorspronklike EMatrix-wiskunde om die vier vaste kameras se posisies, rigtings en brandpuntafstand te bereken. Die program skakel jaarts na meter om en pas die asse aan. `parity.mjs` toets die projeksies met R7.52. Die bouprogram sluit die berekende kameras by die plaaslike bladsy in.
- `scene.mjs` vorm ’n klein JSON-beskrywing met die kaartnaam, tydstap, skerm, lens en toepaslike liggame. ’n Vaste resep bou die terrein en klubhuis op aanvraag. HeavyMetal2 se `fidelity` lewer die detailbegroting en vlak van geometriese detail. `matstack` meng twee graslae. `primitives` vorm die klein bal op hoë detail. `batcher` groepeer blokke van dieselfde geometrie en materiaal. Dit is ’n seleksie van die pakketfunksies. Daar is geen volledige terreinherbou, dinamiese waterfisika of outomatiese hardewaremeting nie.
- Die oorsig en die twee inwoneruitsigte deel een doek. By ’n wisseling van kamera verander die spelklok nie. Die inligtingspaneel is vir die mens wat die proef nagaan. Dit wys albei se herinneringe en is nie die invoer na die inwoners nie. Die bladsy is ’n plaaslike demonstrasie binne een vertroude proses.

## Herhaal

Gebruik Node 22 of 24 in hierdie gids. Die twee draagbare opdragte benodig geen private lêers nie.

```sh
node --test green.test.mjs
node headless.mjs
```

Vir die opsionele kamera- en blaaierproewe benodig jy die repo se Fengari-CLI, die plaaslike Lua-lêer, HeavyMetal2 met esbuild en Three.js, en ’n bestaande Chrome met Playwright. Gee absolute paaie. Die uitset hoort buite Git.

```sh
node parity.mjs "<EMatrix_Math.lua>"
node build.cjs "<HeavyMetal2>" "<EMatrix_Math.lua>" "<uitset>"
node browser.cjs "<playwright-core>" "<uitset>/Syferbaan-53.html"
```

Vir die ekstra geheuetoets, bou die plaaslike living-town se `cartridge.ts` as ’n Node CommonJS-bundel met esbuild en die spel se leë beeldlaaiers vir WebP, PNG en JPG. Stel `TOWN_API` op die absolute pad van die plaaslike .cjs-lêer en herhaal `node --test green.test.mjs`. Hou die bundel privaat.
