# pk680sh
# Systémová príručka
## 1. Úvod
Táto systémová príručka opisuje technické aspekty AI nadstavby integrovanej do existujúcej adaptívnej vzdelávacej aplikácie EduGuide. Existujúca aplikácia EduGuide je zameraná na adaptívne vzdelávanie programovania v jazyku Python. V rámci záverečnej práce bola rozšírená o AI podporu, ktorá umožňuje generovanie adaptívnych nápovedí a komunikáciu so študentom prostredníctvom interaktívneho AI chatu. AI nadstavba komunikuje s jazykovým modelom prostredníctvom platformy Ollama.

## 2. Požiadavky na prostredie

Keďže súčasťou projektu je AI integrácia, prostredie musí podporovať beh lokálneho jazykového modelu. Aplikácia využíva nástroj **Ollama**, pomocou ktorého je možné spúšťať veľké jazykové modely priamo na lokálnom zariadení bez potreby externej cloudovej služby.

V projekte je použitý model:

```bash
gpt-oss:20b
```

Tento model slúži na generovanie odpovedí, adaptívnych nápovedí a podporu spätnej väzby pre študenta.

### 2.1 Ollama

Na používanie AI časti je potrebné mať nainštalovanú aplikáciu Ollama.

Ollama je dostupná na oficiálnej stránke:

```text
https://ollama.com/download
```

Po inštalácii je potrebné stiahnuť požadovaný model:

```bash
ollama pull gpt-oss:20b
```

Pred spustením aplikácie je vhodné overiť, že model je dostupný a beží lokálne:

```bash
ollama run gpt-oss:20b
```

### 2.2 Konfigurácia pripojenia k Ollama

Backend aplikácie komunikuje s lokálnou službou Ollama prostredníctvom HTTP rozhrania.

Adresa služby sa nastavuje pomocou premennej prostredia:

```bash
OLLAMA_BASE_URL
```

Predvolená hodnota je:

```text
http://127.0.0.1:11434
```

Ak je aplikácia spustená v inom prostredí, napríklad v Docker kontajneri, môže byť potrebné túto adresu upraviť podľa spôsobu komunikácie medzi backendom a lokálne spustenou službou Ollama.

### 2.3 Backend

AI funkcionalita je implementovaná v backendovej časti aplikácie vo frameworku **Flask**.

Backend odosiela do modelu:

- pripravený kontext úlohy,
- otázku študenta,
- informácie o jeho odovzdanom riešení.

Následne spracuje odpoveď vygenerovanú modelom.

Na komunikáciu s modelom sa používa knižnica:

```text
requests
```
Odpoveď je získavaná cez API endpoint Ollama.

Závislosti backendu sú definované v súbore `requirements.txt`. Súbor obsahuje najmä knižnice potrebné na spustenie webovej aplikácie, prácu s databázou, spracovanie dát a komunikáciu s AI modelom:

```text
Flask==3.1.0
Flask-SQLAlchemy==3.1.1
psycopg2-binary==2.9.10
openpyxl==3.1.2
flask-cors
pomdp_py
numpy
pandas
scipy
flask_session
python-dotenv
requests
bs4
```
### 2.4 Hardvérové požiadavky

AI časť má vyššie hardvérové požiadavky ako samotná webová aplikácia.

Pre základný beh aplikácie postačuje bežný počítač, avšak pre lokálne spúšťanie modelu `gpt-oss:20b` sa odporúča výkonnejšie zariadenie.

Odporúčané požiadavky:

- minimálne 16 GB RAM,
- viacjadrový procesor,
- dostatok voľného miesta na disku pre uloženie modelu.

Pri slabšom hardvéri môže byť generovanie odpovedí pomalé alebo nemusí byť možné model pohodlne spustiť.

### 2.5 Ďalšie požiadavky

Okrem AI časti aplikácia využíva:

- databázu **PostgreSQL**,
- backend v jazyku **Python 3.12**,
- Docker Compose na spustenie aplikácie.

Projekt je možné spustiť pomocou Docker Compose, ktorý zjednodušuje spustenie backendu a databázy. Samotná služba Ollama však musí byť dostupná pre backend cez nastavenú adresu `OLLAMA_BASE_URL`.

### 2.6 Zhrnutie požiadaviek

Pre správne fungovanie systému je potrebné pripraviť:

- nainštalovanú aplikáciu Ollama,
- stiahnutý a dostupný model `gpt-oss:20b`,
- správne nastavenú premennú `OLLAMA_BASE_URL`,
- Python backend s potrebnými knižnicami,
- databázu PostgreSQL,
- Docker Compose,
- webový prehliadač na používanie aplikácie.
## 3. Štruktúra projektu
Projekt je rozdelený na viacero častí. Z pohľadu AI integrácie je najdôležitejšia hlavná aplikácia `student_testing_app`, ktorá obsahuje backend, frontend, dátové súbory, databázovú konfiguráciu a súbory potrebné na spustenie aplikácie.

```text
student_testing_app/
├── backend/
│   ├── app.py
│   ├── api_routes.py
│   ├── ollama_client.py
│   ├── prompts.py
│   ├── llm_context.py
│   ├── rules.md
│   ├── models.py
│   ├── config.py
│   ├── requirements.txt
│   └── algorithms/
│
├── frontend/
│   ├── chat.html
│   ├── feedback.html
│   ├── feedback_visualization.html
│   ├── hlavnytest.html
│   ├── analyza.html
│   └── *.js
│
├── final_dataset.csv
├── final_MCQ.csv
├── load_questions.py
├── init.sql
├── Dockerfile
├── docker-compose.yml
└── .env
```

Z hľadiska AI časti je kľúčový najmä priečinok `backend`.

Súbor `ollama_client.py` zabezpečuje komunikáciu s lokálne spusteným jazykovým modelom cez službu Ollama. Backend posiela modelu pripravené správy a prijíma vygenerovanú odpoveď, ktorá je následne zobrazená používateľovi alebo použitá pri spätnej väzbe.

Súbor `prompts.py` obsahuje pripravené textové inštrukcie pre jazykový model. Tieto prompty určujú, akým spôsobom má AI odpovedať, aký štýl má použiť a aké informácie má pri generovaní spätnej väzby zohľadniť. Vďaka tomu nie je odpoveď modelu úplne voľná, ale je riadená podľa cieľa aplikácie.

Súbor rules.md dopĺňa súbory prompts.py a llm_context.py. Zatiaľ čo prompts.py pripravuje konkrétne výzvy pre model a llm_context.py zhromažďuje kontext otázky a odpovede študenta, rules.md definuje všeobecné hranice správania AI asistenta. Spoločne tieto súbory zabezpečujú, že odpovede modelu sú stručné, pedagogicky vhodné a neobsahujú priame riešenia úloh.
  
Súbor `llm_context.py` slúži na prípravu kontextu pre AI model. Kontext môže obsahovať informácie o otázke, očakávanej odpovedi, odpovedi študenta alebo o priebehu testovania. Táto časť je dôležitá, pretože kvalita odpovede jazykového modelu závisí od toho, aké údaje dostane na vstupe.

Súbor `api_routes.py` obsahuje API endpointy, cez ktoré frontend komunikuje s backendom. V rámci týchto endpointov sa spracúvajú požiadavky používateľa, vyhodnocujú sa odpovede a v prípade potreby sa volá AI modul. AI teda nie je samostatnou aplikáciou, ale je integrovaná do backendovej logiky testovacieho systému.

Vo frontendovej časti sú pre AI funkcionalitu dôležité najmä súbory súvisiace s chatom a spätnou väzbou. Stránka `chat.html` a príslušné JavaScript súbory umožňujú používateľovi komunikovať s AI asistentom. Stránky `feedback.html` a `feedback_visualization.html` slúžia na zobrazenie spätnej väzby a výsledkov, ktoré môžu byť doplnené o AI generovaný obsah.

Dátové súbory `final_dataset.csv` a `final_MCQ.csv` obsahujú otázky, s ktorými systém pracuje. Tieto dáta sú dôležité aj pre AI časť, pretože model môže pri generovaní odpovede alebo spätnej väzby vychádzať z konkrétnej otázky, očakávanej odpovede a kategórie úlohy.

Konfiguračné súbory `.env` a `config.py` uchovávajú nastavenia potrebné na beh aplikácie. Pre AI integráciu je dôležitá najmä premenná `OLLAMA_BASE_URL`, ktorá určuje adresu lokálnej služby Ollama.

Súbory `Dockerfile` a `docker-compose.yml` slúžia na jednoduchšie spustenie aplikácie a databázy. AI model musí byť dostupný pre backend cez nastavenú adresu `OLLAMA_BASE_URL`.

Ostatné časti projektu, ako `dataset_processing` a `simulations`, slúžia hlavne na prípravu dát a experimentovanie s algoritmami výberu otázok. Nie sú priamou súčasťou AI komunikácie s používateľom, ale poskytujú podkladové dáta a algoritmické komponenty, ktoré hlavná aplikácia využíva.

## 4. Spustenie aplikácie
Pred spustením aplikácie je potrebné prejsť do priečinka aplikácie:

```bash
cd attachments/student_testing_app
```

Python závislosti backendu sa nainštalujú príkazom:

```bash
cd backend
pip install -r requirements.txt
cd ..
```

Pred spustením aplikácie je potrebné mať spustený model v Ollama:

```bash
ollama run gpt-oss:20b
```

Aplikácia sa spustí pomocou Docker Compose:

```bash
docker compose up --build
```

Po úspešnom spustení budú AI endpointy aplikácie používať lokálny model `gpt-oss:20b`.

## 5. Tok spracovania požiadavky pre AI model
Kontext pre jazykový model sa pripravuje na základe aktuálnej úlohy a riešenia študenta. Hlavnú úlohu pri jeho zostavení má súbor `llm_context.py`, ktorý vytvára textový opis situácie odosielaný do modelu.

Kontext obsahuje najmä:

- zadanie aktuálnej úlohy,
- vstupné údaje viditeľné pre študenta,
- očakávaný formát výstupu,
- kategóriu úlohy,
- aktuálny kód študenta,
- výstup študentovho programu.

Model nedostáva automaticky všetky interné údaje systému. Skryté vstupy a presné očakávané hodnoty sa do kontextu nevkladajú, aby sa študentovi neprezradilo riešenie úlohy. Ak sú vstupy skryté, model dostane iba všeobecnú informáciu, napríklad `Hidden from the student`.

Bezpečný súhrn vstupov pripravuje funkcia `_build_llm_input_summary()` v súbore `api_routes.py`. Nápovedu k očakávanému formátu výstupu pripravuje funkcia `_build_output_format_hint()`, ktorá určuje, či má mať výstup napríklad formu čísla, reťazca, zoznamu, slovníka alebo viacriadkového textu.

Následne sa pripravený kontext odovzdá do súboru `prompts.py`, kde sa spolu s pravidlami zo súboru `rules.md` vytvorí výsledná správa pre model. Táto správa sa odošle cez `ollama_client.py` do lokálne spusteného modelu v Ollama.

Celý tok spracovania je možné zhrnúť nasledovne:

```text
api_routes.py
→ pripraví bezpečný súhrn vstupov a formát výstupu
→ llm_context.py zostaví kontext úlohy
→ prompts.py pridá pravidlá a správu študenta
→ ollama_client.py odošle požiadavku do modelu cez Ollama
```

## 6. Adaptívna nápoveda a AI chat

AI chat a adaptívna nápoveda používajú rovnaký jazykový model `gpt-oss:20b`, rovnaké pravidlá zo súboru `rules.md` a rovnaký mechanizmus komunikácie cez `ollama_client.py`. V aplikácii však majú odlišný účel a spúšťajú sa v inom kontexte.

### 6.1 Adaptívna nápoveda

Adaptívna nápoveda je naviazaná priamo na riešenie konkrétnej úlohy. Spúšťa sa vtedy, keď študent odošle svoj kód na vyhodnotenie a systém potrebuje poskytnúť spätnú väzbu k jeho riešeniu.

Backend pripraví kontext úlohy, aktuálny kód študenta, výstup programu a očakávaný formát výstupu. Model následne vytvorí krátku spätnú väzbu alebo nápovedu podľa pravidiel v `rules.md`.

Adaptívna nápoveda používa najmä:

- aktuálnu otázku,
- kód študenta,
- výstup programu,
- očakávaný formát výstupu,
- pravidlá z `rules.md`.

Cieľom nápovedy nie je poskytnúť hotové riešenie, ale upozorniť študenta na problém a nasmerovať ho k samostatnej oprave.

### 6.2 AI chat

AI chat je samostatná komunikačná časť, v ktorej môže študent klásť otázky počas riešenia úlohy. Chat môže slúžiť na vysvetlenie konkrétneho problému v kóde, ale aj na objasnenie pojmov, postupov alebo všeobecných konceptov z Pythonu.

Ak je chat otvorený pri konkrétnej úlohe, backend do požiadavky pridá aj kontext tejto úlohy. Okrem toho sa pri chate uchováva história komunikácie, aby model vedel nadviazať na predchádzajúce otázky a odpovede.

AI chat používa najmä:

- aktuálnu otázku, ak je dostupná,
- správu študenta,
- históriu konverzácie,
- pravidlá z `rules.md`.

### 6.3 Rozdiel medzi nápovedou a chatom

Rozdiel medzi oboma časťami je najmä v spôsobe použitia.

Adaptívna nápoveda:

```text
študent odošle riešenie
→ systém pripraví kontext aktuálneho kódu a výstupu
→ AI vráti krátku spätnú väzbu alebo nápovedu
```

## 7. História komunikácie

História komunikácie sa používa najmä v AI chate. Pri jednorazovej adaptívnej nápovede sa história nepoužíva rovnakým spôsobom, pretože nápoveda pracuje hlavne s aktuálnym kódom a výstupom študenta.

V backendovej časti je história uložená v premennej `history_store`, ktorá sa nachádza v súbore `api_routes.py`. Slúži ako jednoduché úložisko konverzácií počas behu aplikácie.

Pri odoslaní správy do AI chatu backend identifikuje aktuálnu reláciu pomocou `session_id`. Pre každú reláciu sa uchováva samostatná história komunikácie. Táto história sa následne odovzdáva do funkcie `build_messages()` v súbore `prompts.py`.

Funkcia `build_messages()` vytvára výslednú štruktúru správ pre model. Tá pozostáva z:

- systémových pravidiel zo súboru `rules.md`,
- predchádzajúcich správ používateľa a odpovedí asistenta,
- aktuálneho kontextu úlohy,
- najnovšej otázky študenta.

Po vygenerovaní odpovede sa nová správa študenta aj odpoveď asistenta uložia späť do histórie. Vďaka tomu môže AI chat v rámci jednej relácie nadväzovať na predchádzajúcu komunikáciu. Študent sa teda môže pýtať doplňujúce otázky, napríklad „prečo?“ alebo „môžeš to vysvetliť jednoduchšie?“, a model má k dispozícii kontext predchádzajúcich odpovedí.

História je uložená iba v pamäti backendu. Po reštarte aplikácie sa vymaže a nie je ukladaná do databázy ako trvalý záznam konverzácie.

Rozdiel medzi použitím histórie v AI chate a adaptívnej nápovede je nasledovný:

### AI chat

- používa `session_id`,
- ukladá predchádzajúce otázky a odpovede,
- umožňuje nadväzujúcu konverzáciu.

### Adaptívna nápoveda

- pracuje hlavne s aktuálnym kódom a výstupom,
- nepotrebuje históriu konverzácie,
- slúži na jednorazovú spätnú väzbu k riešeniu.

## 8. Známe obmedzenia

AI funkcionalita závisí od lokálne spustenej služby Ollama. Ak Ollama nie je spustená, model nie je stiahnutý alebo premenná `OLLAMA_BASE_URL` nie je správne nastavená, AI chat a adaptívne nápovedy nebudú dostupné. Backend v takom prípade nedokáže získať odpoveď od jazykového modelu.

AI model nemusí vždy odpovedať úplne presne. Aj keď dostáva pripravený kontext úlohy, môže nesprávne pochopiť zámer študenta, poskytnúť príliš všeobecnú nápovedu alebo nesprávne vyhodnotiť logiku riešenia. Preto AI podpora slúži ako pomocný mechanizmus, nie ako jediný zdroj pravdy.

Obmedzená je aj história chatu. Tá sa uchováva iba v pamäti backendu počas behu aplikácie. Po reštarte servera sa história stratí a nie je dostupná ako trvalý záznam v databáze. História je zároveň viazaná na konkrétnu reláciu a neslúži ako dlhodobý profil študenta.

Výkon AI časti závisí od hardvéru zariadenia, na ktorom beží Ollama a lokálny model. Pri väčšom modeli, ako je `gpt-oss:20b`, môže byť generovanie odpovedí pomalšie, najmä na slabších počítačoch.

Ďalším obmedzením je veľkosť a kvalita posielaného kontextu. Model pracuje iba s informáciami, ktoré mu backend pripraví. Ak je kontext neúplný, príliš stručný alebo nesprávne zostavený, odpoveď modelu môže byť menej užitočná. Zároveň nie je vhodné posielať príliš veľa údajov, pretože to môže zhoršiť prehľadnosť promptu a spomaliť spracovanie.

Hlavné obmedzenia:

- funkcionalita závisí od lokálne spustenej služby Ollama,
- model môže niekedy odpovedať nepresne alebo príliš všeobecne,
- história chatu sa neukladá trvalo do databázy,
- rýchlosť odpovedí závisí od výkonu hardvéru,
- kvalita odpovede závisí od kvality pripraveného kontextu.
