# HAPiHole

Een Home Assistant custom integration voor het schakelen van Pi-hole clients
tussen twee groepen.

## Installatie

1. Kopieer de map `custom_components/hapihole` naar de Home Assistant
   configuration directory.
2. Herstart Home Assistant.
3. Voeg **Pi-hole Client Groups** toe via **Instellingen > Apparaten &
   services > Integratie toevoegen**.
4. Voer de volledige Pi-hole basis-URL en het wachtwoord in. Voorbeelden:
   - `https://pihole.local`
   - `https://192.168.1.10:443`
   - `http://pihole.local`
   - `http://192.168.1.10:80`
   Voeg `http://` of `https://` altijd toe. Voeg **niet** `/api` of `/admin`
   toe; de integratie voegt `/api` zelf toe.
   Als 2FA is ingeschakeld, voer ook de huidige TOTP-code in.
5. Kies het globale groepstel:
   - de ingeschakelde groep betekent internettoegang;
   - de uitgeschakelde groep betekent geblokkeerde internettoegang.

Het icoon wordt vanuit `custom_components/hapihole/brand/icon.png` geladen.
Deze locatie is vereist voor de huidige Home Assistant-branding API. Na een
update van de integratie moet Home Assistant opnieuw worden gestart. Indien
het oude icoon in de browser nog wordt gecachet, voer dan een harde reload uit
(bijvoorbeeld Ctrl+Shift+R).

## Per-client instellingen

Open bij de integratie **Configureren**:

- **Configureer het globale groepstel** stelt het standaardstel in.
- **Configureer een client** stelt voor een specifieke client een eigen stel
  groepen in.
- **Verwijder een clientinstelling** maakt de globale instelling opnieuw
  geldig voor die client.

Voor elke geconfigureerde Pi-hole client wordt een switch aangemaakt. De switch
zet de client naar precies één groep bij in- of uitschakelen. De extra
attributen tonen de huidige groepnamen en de gekozen ingeschakelde en
uitgeschakelde groepen.

De integratie pollt niet automatisch. Gebruik de button
**Clients synchroniseren** op de integratie om de clientlijst handmatig te
controleren. Wanneer een nieuwe client in Pi-hole wordt aangemaakt, wordt
automatisch een switch toegevoegd. Een client die uit Pi-hole wordt
verwijderd, wordt niet langer beschikbaar.

## Pi-hole API

De integration gebruikt Pi-hole API v6:

- `POST /api/auth`
- `GET /api/groups`
- `GET /api/clients`
- `PUT /api/clients/{client}`

Voer als URL bijvoorbeeld `https://pi.hole` in. Als de URL al op `/api` eindigt,
wordt deze niet nogmaals toegevoegd.

Voor HTTPS wordt het certificaat standaard gecontroleerd. Gebruik bij een
self-signed certificaat de optie **HTTPS-certificaat verifiëren** uit en
controleer dat je dit certificaat vertrouwt. Zet deze optie alleen uit voor
een vertrouwd lokaal netwerk. Een HTTPS-URL versleutelt het wachtwoord tijdens
verzending; een HTTP-URL doet dit niet.

## Debuglogging

Voeg dit toe aan `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.hapihole: debug
```

Herstart Home Assistant en probeer de integratie opnieuw toe te voegen. De logs
tonen de gebruikte URL, HTTP-methode, HTTP-status en de concrete
verbindingsfout. Wachtwoorden en sessietokens worden niet gelogd.
