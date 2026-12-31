# googleService

Extension XCore — point d'entrée `ext.google` : gestion complète de Gmail,
Google Calendar, Google Drive et Google Contacts (People API) au nom d'un
utilisateur ayant lié son compte Google.

**Volontairement stateless** : ce service ne connaît ni les utilisateurs ni
la base de données. Chaque appel reçoit un `access_token` déjà valide — la
résolution utilisateur → `OAuthAccount` → access_token (avec rafraîchissement
si expiré) est la responsabilité du plugin auth (actions IPC `xauth.google.*`),
seul détenteur des jetons chiffrés. `googleService` ne fait que composer les
appels HTTP vers les API Google et gérer le cycle de vie `BaseService`
(client HTTP partagé).

## Fonctionnalités

**Gmail** (scope `gmail.modify`) :
- Messages : envoi avec pièces jointes (`send_email`), liste/lecture,
  corbeille/restauration, suppression permanente, gestion des labels
- Batch : `batch_modify_messages`, `batch_delete_messages` (max 1000)
- Threads : liste, lecture, corbeille, restauration, suppression, labels
- Push notifications : `watch_messages`, `stop_messages` (Pub/Sub)
- Sync incrémentale : `list_history` (depuis un historyId)
- Labels : CRUD complet
- Drafts : CRUD + envoi, avec pièces jointes
- Profil (`get_profile`)

**Google Calendar** (scope `calendar`) :
- Agendas : liste, lecture, création, mise à jour, suppression, purge
  (`clear_calendar`)
- Événements : CRUD, déplacement entre agendas (`move_event`), création
  rapide en langage naturel (`quick_add_event`)
- Disponibilité (`query_freebusy`)

**Google Drive** (scope `drive`) :
- Fichiers : liste, lecture, création (upload multipart), mise à jour,
  suppression, copie, téléchargement, export
- Dossiers : création, liste des enfants
- Permissions : liste, ajout (utilisateur ou lien partagé), suppression
- Corbeille : trash / untrash
- Infos : `get_about` (quota, utilisateur)

**Google Contacts** (People API, scope `contacts`) :
- Contacts : liste, lecture, création, mise à jour, suppression, recherche
- Groupes : liste, lecture, création, suppression
- Membres : ajout/retrait de contacts dans un groupe

## Fiabilité

- **Retry automatique** sur erreurs transitoires (429, 500, 502, 503, 504)
  avec backoff exponentiel et respect du header `Retry-After`.
- **Boundary multipart** aléatoire (UUID) pour éviter les collisions.
- **DRY** : gestion d'erreur centralisée via `_parse_response` / `_request_raw`.

## Configuration

> `xcore-agent` installe cette extension dans `extensions/googleservice/` (nom en minuscules) : le chemin
> `module:` ci-dessous suit ce dossier. Avec un clone manuel, adaptez-le au nom de votre dossier.

```yaml
services:
  extensions:
    google:
      module: extensions.googleservice.service:GoogleServiceClient
      config:
        timeout: 10
```

## Utilisation

```python
google = self.get_service("ext.google")

# Gmail — envoi avec pièce jointe
await google.send_email(access_token, to="a@b.com", subject="Rapport",
    body_text="Voir le PDF en pièce jointe",
    attachments=[{"filename": "rapport.pdf", "content": pdf_bytes, "mime_type": "application/pdf"}])

# Gmail — batch
await google.batch_modify_messages(access_token, ["msg1", "msg2"],
    add_label_ids=["STARRED"])

# Gmail — sync incrémentale
profile = await google.get_profile(access_token)
history = await google.list_history(access_token, profile["historyId"])

# Calendar
await google.create_event(access_token, {
    "summary": "Réunion",
    "start": {"dateTime": "2026-09-01T10:00:00+02:00"},
    "end": {"dateTime": "2026-09-01T11:00:00+02:00"},
})

# Drive
folder = await google.create_folder(access_token, "Projets 2026")
uploaded = await google.create_file(access_token, "photo.jpg", content, "image/jpeg", parent_id=folder["id"])
content = await google.download_file(access_token, uploaded["id"])

# Contacts
contacts = await google.list_contacts(access_token, person_fields="names,emailAddresses")
await google.create_contact(access_token, {"names": {"givenName": "Alice"}, "emailAddresses": [{"value": "alice@example.com"}]})
```

Détail complet des méthodes dans [INTEGRATION.md](INTEGRATION.md).

## Gestion d'erreurs

Toute réponse 4xx/5xx de l'API Google lève `GoogleAPIError(status_code, detail)` :

```python
from extensions.googleservice.errors import GoogleAPIError

try:
    await google.send_email(access_token, to="a@b.com", subject="Hi", body_text="...")
except GoogleAPIError as exc:
    logger.warning("Google error %s: %s", exc.status_code, exc.detail)
```

## Structure

```
googleService/
├── service.yaml          # Manifeste de l'extension (v2.0.0)
├── service.py            # GoogleServiceClient (BaseService) — point d'entrée
├── _http.py              # GoogleHTTPMixin — requête Bearer + retry + gestion d'erreur
├── errors.py             # GoogleAPIError
├── services/
│   ├── gmail.py          # GmailMixin — messages, threads, labels, drafts, watch, history
│   ├── calendar.py       # CalendarMixin — agendas, événements, freebusy
│   ├── drive.py          # DriveMixin — fichiers, dossiers, permissions, upload
│   └── contacts.py       # ContactsMixin — People API, groupes, membres
└── tests/
    ├── test_gmail.py     # 52 tests
    ├── test_drive.py     # 35 tests
    ├── test_calendar.py  # 26 tests
    └── test_contacts.py  # 18 tests
```

## Scopes OAuth requis

Voir `app/auth/src/providers/google.py` pour les scopes demandés au
consentement :

| API | Scope requis | Usage |
|-----|-------------|-------|
| Gmail | `gmail.modify` | Lecture/écriture (défaut) |
| Gmail | `gmail.send` | Envoi uniquement |
| Gmail | `https://mail.google.com/` | Suppression permanente (non demandé par défaut) |
| Calendar | `calendar` | Accès complet |
| Drive | `drive.readonly` | Lecture seule |
| Drive | `drive.file` | Création/mise à jour (consent par fichier) |
| Drive | `drive` | Accès complet (suppression, permissions) |
| Contacts | `contacts.readonly` | Lecture seule |
| Contacts | `contacts` | Accès complet |

## Tests

```bash
python -m pytest tests/ -v
# 125 tests — aucun appel réseau réel (httpx.MockTransport)
```
