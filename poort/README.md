# Fidelity · Poort

Gesels met Klein vanaf die foon of die skootrekenaar. Kies **Sol** vir een antwoord van die groot model. Elke antwoord wys watter roete jy gebruik het. **Begin oor** maak die sigbare gesprek skoon en kies weer Klein.

## Begin op die skootrekenaar

Gebruik Node.js 22 of nuwer en een van die plaaslike modelle uit die [Qwen-opstelling](../QUICKSTART.md). Begin in die hoofgids van die repo of die uitgepakte pakket. Geen `npm install` is nodig nie.

**Windows x64 met x64 Node.js en die klein draagbare model** uit stap 2A. Vervang die voorbeeldpad met die gids wat die nagegane GGUF en die uitgepakte CPU-gids bevat. Poort 8080 moet vry wees vir die model, ook wanneer jy ’n ander webpoort kies.

```powershell
node poort/start.mjs --portable "C:\Models\Klein"
```

Die program kontroleer die gewigte van Qwen2.5 0.5B, gebruik die plaaslike `llama-server.exe` uit die vertroude b13418-argief en wag dat sy eie proses op 127.0.0.1 by poort 8080 gereed is. Gebruik slegs ’n gids waarvan jy die argief én die uitgepakte program vertrou. Die program mag langs die GGUF lê, in `b13418` of in die enkele `cpu-…`-gids van die opstelling.

**Met ’n bestaande plaaslike Ollama** uit stap 2B. Maak seker die diens op 127.0.0.1 by poort 11434 is jou eie en `qwen3.5:0.8b` is plaaslik geïnstalleer.

```powershell
node poort/start.mjs
```

Maak die **hele private skakel** wat verskyn in die skootrekenaar se blaaier oop. Hou die venster met die opdrag oop. Ctrl+C sluit die poort, maak die skakel ongeldig en sluit die draagbare model wat Poort self begin het. Jou eie Ollama bly loop. Die koppelsleutel in die skakel gee toegang tot al die roetes wat jy aangeskakel het. Hou die skakel, skerm en enige QR-kode privaat.

## Op ’n foon

Kies een van die volgende. Die webbediener luister net op 127.0.0.1 by poort 7369. Die skootrekenaar doen die werk vir Klein. Jy kan nie sy gewone plaaslike skakel deur Wi-Fi alleen vanaf ’n foon oopmaak nie.

- **Android met USB**. Gebruik een vertroude foon wat reeds vir [ADB](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server) op dié skootrekenaar goedgekeur is. `adb` moet op die PATH wees. Voeg `--usb` by die beginopdrag. Maak die hele koppelskakel op die foon oop. Die program vra ’n nuwe USB-roete vir dieselfde poort en weier om ’n bestaande een te vervang. Hou die foon en poort vir hierdie sessie gereserveer. ADB kan nie twee identiese roetes uitken as iemand een intussen vervang nie. Gebruik Ctrl+C terwyl die kabel nog in is. Ná ’n onderbreking kan jy met `adb reverse --list` kyk of die roete nog bestaan.
- **iPhone of Android met privaat HTTPS**. Gebruik ’n bestaande, vertroude private HTTPS-instaanbediener na `http://127.0.0.1:7369` op die skootrekenaar. Die volle gasheernaam, Origin en Authorization moet behoue bly. Voeg byvoorbeeld `--origin https://poort.example` by met jou eie presiese adres, sonder ’n pad. Gebruik ’n eie oorsprong met ’n geldige sertifikaat, slegs vir die toegelate toestelle. Poort verander geen netwerk- of sertifikaatinstellings nie.

In foonmodus verskyn ’n QR-kode op ondersteunde Node-installasies met ’n plaaslike QR-renderer. Anders gebruik jy die hele skakel. By ’n besige poort kan jy `--port 7370` kies en die instaanbediener dienooreenkomstig instel.

## Sol vir een beurt

Die eienaar van ’n bestaande Vallei-opstelling kan Sol aktiveer. Voltooi eers die vertroude SSH-toets van stap 3. Die model moet reeds op Sol oop wees. Stel die omgewingsveranderlikes in die plaaslike sessie volgens die [modelnotas](model/NOTES.md).

- `FIDELITY_SOL_DIGEST` is die 64 kleinletter-hexsyfers van die nagegane plaaslike model.
- `FIDELITY_SOL_CLOCK` is die relatiewe pad na die werklike Vallei-klok onder LOCALAPPDATA op Sol.
- Die verstek-SSH-naam is `fidelity-sol`. ’n Eienaar kan `FIDELITY_SOL_HOST` vir ’n ander vertroude bynaam of `FIDELITY_SSH_CONFIG` vir ’n absolute pad na ’n eie vertroude SSH-opstelling gebruik. Hou dié besonderhede buite Git.

Voeg `--sol` by. Voorbeelde vir reeds opgestelde toestelle volg.

```powershell
node poort/start.mjs --portable "C:\Models\Klein" --sol --usb
node poort/start.mjs --sol --origin https://poort.example
```

Die kol wys dat die blad aan die skootrekenaar gekoppel is. Die gekose model kan intussen besig wees. Die model word op aanvraag gekontroleer. By ’n fout stop die beurt. Daar is geen outomatiese oorskakeling, herhaling of wekbeurt nie. Sol kry net die teks van jou huidige beurt plus die jongste voltooide pare wat pas. Jy sien hoeveel vorige boodskappe sal saamgaan voordat jy stuur. Die volgende beurt begin weer by Klein.

## Jou poskaart en jou gesprek

**Poskaart** lees ’n `fidelity.reis/1`-JSON van hoogstens 16 KiB op die toestel. Dit plaas die besoeker se naam, waarnemings en nota in ’n wysigbare konsep. Lees dit eers en druk self **Stuur**. Ander velde, die oorspronklike lêer en die reisboek bly onaangeraak. Dit is ’n teksuittreksel en bewys geen reis of identiteit nie.

Per vraag is daar 800 UTF-8-grepe. Hoogstens drie voltooide vraag-antwoordpare plus die nuwe vraag pas binne 3 600 grepe. Die blad laat die oudste hele pare eerste weg. Die poort skryf geen gespreksgeskiedenis na skyf nie. Die gesprek leef in die blad se geheue en die sleutel in die oortjie se sessieberging. Ververs om die gesprek te verloor. ’n Modeldiens of instaanbediener kan sy eie logbeleid hê. **Stop** sluit die versoek. ’n Model kan nog besig wees om die beurt klaar te verwerk.

## Toetse

```powershell
node --test poort/*.test.mjs poort/model/*.test.mjs
```

Die toetse gebruik plaaslike plaasvervangers. Die Python-toetse benodig Python 3 met SQLite. Stel `PYTHON` op die pad na die program as dit nie op die PATH is nie. Kyk in die uitslag vir oorgeslaande toetse. Vir ’n praktiese kontrole, vra Klein om ’n kleur te herhaal en kies dan Sol om die kleur uit die vorige boodskap te noem. Probeer daarna **Begin oor** en kyk dat die gesprek leeg is.
