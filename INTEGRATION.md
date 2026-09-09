# Intégration — googleService

## 1. Déclarer l'extension dans `integration.yaml`

```yaml
services:
  extensions:
    google:
      module: extensions.googleService.service:GoogleServiceClient
      config:
        timeout: 10
```

## 2. Récupérer le service depuis un plugin

Ce service est pensé pour n'être consommé que par le plugin `auth` (seul
détenteur des access tokens Google déchiffrés) :

```python
class MyPlugin(XCorePlugin):
    async def on_load(self):
        self.google = self.get_service("ext.google")
```

Chaque méthode prend `access_token` en premier argument — jamais résolu par
`googleService` lui-même.

## 3. API Gmail

### Messages

#### `send_email(access_token, to, subject, body_text=None, body_html=None, *, cc=None, bcc=None, in_reply_to=None, references=None, attachments=None)`
```python
await google.send_email(access_token, to="a@b.com", subject="Hi", body_text="Bonjour")
```

Avec pièce jointe :
```python
await google.send_email(access_token, to="a@b.com", subject="Rapport",
    body_text="Voir le PDF",
    attachments=[{"filename": "rapport.pdf", "content": pdf_bytes, "mime_type": "application/pdf"}])
```

Avec reply headers (pour replier dans un thread) :
```python
await google.send_email(access_token, to="a@b.com", subject="Re: Question",
    body_text="Ma réponse",
    in_reply_to="original_message_id",
    references="original_message_id")
```

#### `list_messages(access_token, *, query=None, label_ids=None, max_results=50, page_token=None, include_spam_trash=False)`
```python
data = await google.list_messages(access_token, query="from:x@y.com is:unread")
# → {"messages": [...], "resultSizeEstimate": ..., "nextPageToken": ...}
```

#### `get_message(access_token, message_id, *, format="full")`
`format` : `full` | `metadata` | `minimal` | `raw`.

#### `trash_message` / `untrash_message` / `delete_message(access_token, message_id)`
`delete_message` est une suppression **permanente**, irréversible — nécessite
le scope restreint `https://mail.google.com/` non demandé par défaut
(403 sinon). Préférer `trash_message`.

#### `modify_message_labels(access_token, message_id, *, add_label_ids=None, remove_label_ids=None)`

#### `batch_modify_messages(access_token, message_ids, *, add_label_ids=None, remove_label_ids=None)`
Modifie les labels de plusieurs messages en une seule requête (max 1000).
```python
await google.batch_modify_messages(access_token, ["m1", "m2", "m3"],
    add_label_ids=["STARRED"], remove_label_ids=["UNREAD"])
```

#### `batch_delete_messages(access_token, message_ids)`
Supprime définitivement plusieurs messages (max 1000).

#### `get_attachment(access_token, message_id, attachment_id)`
Retourne `{"size": int, "data": <base64url>}` — décoder avec
`base64.urlsafe_b64decode`.

### Push notifications

#### `watch_messages(access_token, topic_name, *, label_ids=None, label_filter_behavior="INCLUDE")`
S'abonne aux notifications push via Pub/Sub.
```python
result = await google.watch_messages(access_token, "projects/my/topics/gmail")
# → {"historyId": "12345", "expiration": "1700000000"}
```

#### `stop_messages(access_token)`
Arrête les notifications push.

### Sync incrémentale

#### `list_history(access_token, start_history_id, *, label_id=None, history_types=None, page_token=None, max_results=100)`
```python
profile = await google.get_profile(access_token)
history = await google.list_history(access_token, profile["historyId"], label_id="INBOX")
# → {"history": [...], "historyId": "...", "nextPageToken": "..."}
```

### Threads

#### `list_threads`, `get_thread`, `trash_thread`, `untrash_thread`, `delete_thread`, `modify_thread_labels`
Mêmes conventions que les messages. `untrash_thread` restaure depuis la
corbeille, `delete_thread` est permanent.

### Labels

`list_labels`, `get_label`, `create_label`, `update_label`, `delete_label`

### Drafts

`list_drafts`, `get_draft`, `create_draft`, `update_draft`, `send_draft`, `delete_draft`

`create_draft` et `update_draft` supportent le paramètre `attachments` (même
format que `send_email`).

### Profil

#### `get_profile(access_token)`
```python
profile = await google.get_profile(access_token)
# → {"emailAddress": "...", "messagesTotal": ..., "threadsTotal": ..., "historyId": "..."}
```

## 4. API Calendar

### Agendas

`list_calendar_list`, `get_calendar_list_entry`, `subscribe_calendar`,
`unsubscribe_calendar`, `create_calendar`, `get_calendar`, `update_calendar`,
`delete_calendar`, `clear_calendar`

### Événements

#### `list_events(access_token, calendar_id="primary", *, time_min=None, time_max=None, query=None, max_results=50, page_token=None, single_events=True, order_by="startTime")`
```python
events = await google.list_events(access_token, time_min="2026-09-01T00:00:00Z")
```

#### `get_event` / `create_event` / `update_event` / `delete_event`
```python
await google.create_event(access_token, {
    "summary": "Réunion",
    "start": {"dateTime": "2026-09-01T10:00:00+02:00"},
    "end": {"dateTime": "2026-09-01T11:00:00+02:00"},
    "attendees": [{"email": "a@b.com"}],
}, send_updates="all")
```

`event` suit le schéma Event de l'API Google Calendar tel quel — aucune
validation applicative côté `googleService`. `send_updates` :
`"all"` | `"externalOnly"` | `"none"`.

#### `move_event(access_token, event_id, destination_calendar_id, calendar_id="primary")`

#### `quick_add_event(access_token, text, calendar_id="primary")`
Création en langage naturel (ex. `"Déjeuner demain midi"`).

### Disponibilité

#### `query_freebusy(access_token, time_min, time_max, calendar_ids)`

## 5. API Drive

### Fichiers

#### `list_files(access_token, *, query=None, page_token=None, page_size=50, fields=None, order_by=None, supports_all_drives=True, include_items_from_all_drives=True)`
```python
files = await google.list_files(access_token, query="name contains 'rapport'")
# → {"files": [...], "nextPageToken": ...}
```

#### `get_file(access_token, file_id, *, fields=None, supports_all_drives=True)`

#### `create_file(access_token, name, file_content, mime_type, *, parent_id=None, description=None, supports_all_drives=True, fields=...)`
Upload multipart. Pour les gros fichiers (>5MB), le plugin gère automatiquement.
```python
with open("photo.jpg", "rb") as f:
    result = await google.create_file(access_token, "photo.jpg", f.read(), "image/jpeg")
# → {"id": "...", "name": "photo.jpg", "mimeType": "...", ...}
```

#### `update_file(access_token, file_id, *, name=None, description=None, parent_id=None, add_parents=None, remove_parents=None, file_content=None, mime_type=None, supports_all_drives=True, fields=...)`
Mise à jour des métadonnées et/ou du contenu. Si `file_content` est fourni,
upload multipart ; sinon, PATCH JSON sur les métadonnées.

#### `delete_file(access_token, file_id, *, supports_all_drives=True)`
Suppression **permanente**. Préférer `trash_file`.

#### `copy_file(access_token, file_id, name, *, parent_id=None, supports_all_drives=True, fields=...)`

#### `download_file(access_token, file_id, *, supports_all_drives=True) → bytes`
Retourne le contenu binaire du fichier.

#### `export_file(access_token, file_id, mime_type, *, supports_all_drives=True) → bytes`
Exporte un fichier Google Workspace (Docs, Sheets, Slides) au format demandé.

#### `trash_file` / `untrash_file(access_token, file_id, *, supports_all_drives=True)`

### Dossiers

#### `create_folder(access_token, name, *, parent_id=None, description=None, supports_all_drives=True, fields=...)`
```python
folder = await google.create_folder(access_token, "Projets 2026")
```

#### `list_folder_children(access_token, folder_id, *, page_token=None, page_size=50, fields=..., order_by="name", supports_all_drives=True)`

### Permissions

#### `list_permissions(access_token, file_id, *, supports_all_drives=True, fields=...)`
```python
perms = await google.list_permissions(access_token, file_id)
# → [{"id": "p1", "type": "user", "role": "writer", "emailAddress": "..."}]
```

#### `add_permission(access_token, file_id, permission, *, send_notification=True, supports_all_drives=True, fields=...)`
```python
await google.add_permission(access_token, file_id,
    {"type": "user", "role": "writer", "emailAddress": "colleague@example.com"})
# Lien partagé :
await google.add_permission(access_token, file_id,
    {"type": "anyone", "role": "reader"}, send_notification=False)
```

#### `remove_permission(access_token, file_id, permission_id, *, supports_all_drives=True)`

### À propos

#### `get_about(access_token, *, fields="user,storageQuota,maxUploadSize")`
```python
about = await google.get_about(access_token)
# → {"user": {"displayName": "...", "emailAddress": "..."}, "storageQuota": {...}}
```

## 6. API Contacts (People API)

### Contacts

#### `list_contacts(access_token, *, page_token=None, page_size=100, person_fields="names,emailAddresses,phoneNumbers,organizations,metadata", sort_order="LAST_MODIFIED_DESCENDING")`
```python
result = await google.list_contacts(access_token, person_fields="names,emailAddresses")
# → {"connections": [...], "totalItems": ..., "nextPageToken": ...}
```

#### `get_contact(access_token, resource_name, *, person_fields=...)`
```python
contact = await google.get_contact(access_token, "people/c1234567890")
```

#### `create_contact(access_token, contact, *, person_fields=...)`
```python
await google.create_contact(access_token, {
    "names": {"givenName": "Alice", "familyName": "Martin"},
    "emailAddresses": [{"value": "alice@example.com"}],
})
```

#### `update_contact(access_token, resource_name, contact, *, person_fields=..., update_person_fields="names,emailAddresses,phoneNumbers,organizations")`

#### `delete_contact(access_token, resource_name)`

#### `search_contacts(access_token, query, *, page_size=30, read_mask=...)`
```python
results = await google.search_contacts(access_token, "Alice")
# → [{"person": {"resourceName": "people/c1", "names": [...]}}]
```

### Groupes de contacts

#### `list_contact_groups`, `get_contact_group`, `create_contact_group`, `delete_contact_group`
```python
await google.create_contact_group(access_token, "VIP")
```

#### `add_to_contact_group(access_token, group_resource_name, contact_resource_names)`

#### `remove_from_contact_group(access_token, group_resource_name, contact_resource_names)`

## 7. Gestion d'erreurs

Toute réponse HTTP ≥ 400 lève `GoogleAPIError(status_code, detail)` — capturer
autour de chaque appel si l'appelant doit distinguer les cas (token expiré,
quota dépassé, ressource introuvable, etc.).

Le retry automatique s'applique sur les erreurs transitoires (429, 500, 502,
503, 504) avec backoff exponentiel. Les erreurs 4xx (400, 401, 403, 404)
ne sont pas retentées.

## 8. Health check

```python
ok, msg = await google.health_check()
```

## 9. Portée volontairement hors de ce service

- Résolution `user_id` → `OAuthAccount` → `access_token` (avec refresh) :
  plugin `auth`, actions IPC `xauth.google.*`.
- Stockage/chiffrement des tokens Google (Fernet, clé `OAUTH_TOKEN_KEY`) :
  plugin `auth` également.
