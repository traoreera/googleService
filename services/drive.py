"""
Google Drive — fichiers, dossiers, permissions, shared drives, téléchargement.

`DriveMixin` est composé dans `GoogleServiceClient` (voir service.py),
jamais instancié seul : il suppose `_request`/`_request_upload`/`_headers`
de `GoogleHTTPMixin` (_http.py) déjà présents sur `self`.

Scopes requis (selon les opérations) :
  - drive.readonly : list_files, get_file, download_file, export_file,
                     list_permissions, get_about, list_folder_children
  - drive.file     : create_file, update_file, create_folder (consent per-file)
  - drive          : delete_file, copy_file, trash_file, untrash_file,
                     add_permission, remove_permission (accès complet)
"""

from __future__ import annotations

from typing import Any, Optional

from .._http import GoogleHTTPMixin

_DRIVE_BASE_URL = "https://www.googleapis.com/drive/v3"
_DRIVE_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3"


class DriveMixin(GoogleHTTPMixin):
    """Nécessite les scopes Google Drive appropriés (voir docstring du module).
    Le scope `drive` couvre toutes les opérations ; `drive.file` suffit pour
    les créations/mises à jour sans suppression."""

    # ── Files ────────────────────────────────────────────────────────────────

    async def list_files(
        self,
        access_token: str,
        *,
        query: Optional[str] = None,
        page_token: Optional[str] = None,
        page_size: int = 50,
        fields: Optional[str] = None,
        order_by: Optional[str] = None,
        supports_all_drives: bool = True,
        include_items_from_all_drives: bool = True,
    ) -> dict[str, Any]:
        """Liste les fichiers accessibles par l'utilisateur.

        Args:
            query: filtre de recherche Google Drive (ex: ``"name contains 'report'"``,
                ``"'folderId' in parents"``, ``"mimeType = 'application/pdf'"``).
            page_token: token de pagination.
            page_size: nombre max de résultats par page (1-1000, défaut 50).
            fields: champs à retourner (ex: ``"files(id,name,mimeType,size)"``).
            order_by: tri (ex: ``"name"``, ``"modifiedTime desc"``).
            supports_all_drives: inclure les shared drives.
            include_items_from_all_drives: inclure les items des shared drives.

        Returns:
            Dict avec clé ``files`` (liste) et optionnellement ``nextPageToken``.
        """
        params: dict[str, Any] = {"pageSize": min(page_size, 1000)}
        if query:
            params["q"] = query
        if page_token:
            params["pageToken"] = page_token
        if fields:
            params["fields"] = f"nextPageToken, files({fields})" if "files" not in fields else fields
        if order_by:
            params["orderBy"] = order_by
        params["supportsAllDrives"] = str(supports_all_drives).lower()
        params["includeItemsFromAllDrives"] = str(include_items_from_all_drives).lower()
        return await self._request("GET", f"{_DRIVE_BASE_URL}/files", access_token, params=params)

    async def get_file(
        self,
        access_token: str,
        file_id: str,
        *,
        fields: Optional[str] = None,
        supports_all_drives: bool = True,
    ) -> dict[str, Any]:
        """Récupère les métadonnées d'un fichier.

        Args:
            file_id: identifiant du fichier.
            fields: champs à retourner (défaut: tous).
            supports_all_drives: supporte les shared drives.
        """
        params: dict[str, Any] = {
            "supportsAllDrives": str(supports_all_drives).lower(),
        }
        if fields:
            params["fields"] = fields
        return await self._request(
            "GET", f"{_DRIVE_BASE_URL}/files/{file_id}", access_token, params=params,
        )

    async def create_file(
        self,
        access_token: str,
        name: str,
        file_content: bytes,
        mime_type: str,
        *,
        parent_id: Optional[str] = None,
        description: Optional[str] = None,
        supports_all_drives: bool = True,
        fields: Optional[str] = "id,name,mimeType,size,createdTime",
    ) -> dict[str, Any]:
        """Crée un fichier avec son contenu (upload multipart).

        Args:
            name: nom du fichier (ex: ``"rapport.pdf"``).
            file_content: octets bruts du fichier.
            mime_type: type MIME (ex: ``"application/pdf"``).
            parent_id: ID du dossier parent (si None, va dans My Drive).
            description: description du fichier.
            supports_all_drives: supporte les shared drives.
            fields: champs à retourner.

        Returns:
            Métadonnées du fichier créé (id, name, ...).
        """
        metadata: dict[str, Any] = {"name": name}
        if parent_id:
            metadata["parents"] = [parent_id]
        if description:
            metadata["description"] = description

        url = f"{_DRIVE_UPLOAD_URL}/files"
        return await self._request_upload(
            "POST", url, access_token, metadata, file_content, mime_type,
            fields=fields,
            extra_params={
                "uploadType": "multipart",
                "supportsAllDrives": str(supports_all_drives).lower(),
            },
        )

    async def update_file(
        self,
        access_token: str,
        file_id: str,
        *,
        name: Optional[str] = None,
        description: Optional[str] = None,
        parent_id: Optional[str] = None,
        add_parents: Optional[list[str]] = None,
        remove_parents: Optional[list[str]] = None,
        file_content: Optional[bytes] = None,
        mime_type: Optional[str] = None,
        supports_all_drives: bool = True,
        fields: Optional[str] = "id,name,mimeType,modifiedTime",
    ) -> dict[str, Any]:
        """Met à jour les métadonnées et/ou le contenu d'un fichier.

        Si ``file_content`` est fourni, le contenu est remplacé (upload multipart).
        Sinon, seules les métadonnées sont mises à jour (PATCH JSON).
        """
        metadata: dict[str, Any] = {}
        if name:
            metadata["name"] = name
        if description is not None:
            metadata["description"] = description

        url = f"{_DRIVE_UPLOAD_URL}/files/{file_id}"

        params: dict[str, str] = {}
        if fields:
            params["fields"] = fields
        if add_parents:
            params["addParents"] = ",".join(add_parents)
        if remove_parents:
            params["removeParents"] = ",".join(remove_parents)

        if file_content is not None:
            return await self._request_upload(
                "PATCH", url, access_token, metadata,
                file_content, mime_type or "application/octet-stream",
                fields=fields,
                extra_params={
                    "uploadType": "multipart",
                    "supportsAllDrives": str(supports_all_drives).lower(),
                },
            )

        return await self._request(
            "PATCH", f"{_DRIVE_BASE_URL}/files/{file_id}", access_token,
            json=metadata, params=params,
        )

    async def delete_file(
        self,
        access_token: str,
        file_id: str,
        *,
        supports_all_drives: bool = True,
    ) -> None:
        """Supprime un fichier PERMANENTMENT. Préférer `trash_file`.

        Nécessite le scope ``drive`` (accès complet).
        """
        await self._request(
            "DELETE", f"{_DRIVE_BASE_URL}/files/{file_id}", access_token,
            params={"supportsAllDrives": str(supports_all_drives).lower()},
        )

    async def copy_file(
        self,
        access_token: str,
        file_id: str,
        name: str,
        *,
        parent_id: Optional[str] = None,
        supports_all_drives: bool = True,
        fields: Optional[str] = "id,name,mimeType,createdTime",
    ) -> dict[str, Any]:
        """Copie un fichier existant.

        Args:
            file_id: ID du fichier source.
            name: nom de la copie.
            parent_id: dossier de destination (si None, même dossier que l'original).
        """
        metadata: dict[str, Any] = {"name": name}
        if parent_id:
            metadata["parents"] = [parent_id]

        return await self._request(
            "POST", f"{_DRIVE_BASE_URL}/files/{file_id}/copy", access_token,
            json=metadata,
            params={"supportsAllDrives": str(supports_all_drives).lower(), "fields": fields},
        )

    async def download_file(
        self,
        access_token: str,
        file_id: str,
        *,
        supports_all_drives: bool = True,
    ) -> bytes:
        """Télécharge le contenu binaire d'un fichier.

        Returns:
            Octets bruts du fichier.
        """
        if self._client is None:
            raise RuntimeError("GoogleServiceClient non initialisé")

        resp = await self._client.request(
            "GET",
            f"{_DRIVE_BASE_URL}/files/{file_id}",
            headers=self._headers(access_token),
            params={
                "alt": "media",
                "supportsAllDrives": str(supports_all_drives).lower(),
            },
        )
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            from ..errors import GoogleAPIError
            raise GoogleAPIError(resp.status_code, detail)
        return resp.content

    async def export_file(
        self,
        access_token: str,
        file_id: str,
        mime_type: str,
        *,
        supports_all_drives: bool = True,
    ) -> bytes:
        """Exporte un fichier Google Workspace (Docs, Sheets, Slides) au format demandé.

        Args:
            file_id: ID du fichier Google Workspace.
            mime_type: format cible (ex: ``"application/pdf"``,
                ``"text/csv"``, ``"application/vnd.openxmlformats-officedocument..."``).

        Returns:
            Contenu exporté en octets.
        """
        if self._client is None:
            raise RuntimeError("GoogleServiceClient non initialisé")

        resp = await self._client.request(
            "GET",
            f"{_DRIVE_BASE_URL}/files/{file_id}/export",
            headers=self._headers(access_token),
            params={
                "mimeType": mime_type,
                "supportsAllDrives": str(supports_all_drives).lower(),
            },
        )
        if resp.status_code >= 400:
            try:
                detail = resp.json()
            except Exception:
                detail = resp.text
            from ..errors import GoogleAPIError
            raise GoogleAPIError(resp.status_code, detail)
        return resp.content

    async def trash_file(
        self,
        access_token: str,
        file_id: str,
        *,
        supports_all_drives: bool = True,
    ) -> dict[str, Any]:
        """Déplace un fichier vers la corbeille (réversible)."""
        return await self._request(
            "POST", f"{_DRIVE_BASE_URL}/files/{file_id}/trash", access_token,
            params={"supportsAllDrives": str(supports_all_drives).lower()},
        )

    async def untrash_file(
        self,
        access_token: str,
        file_id: str,
        *,
        supports_all_drives: bool = True,
    ) -> dict[str, Any]:
        """Restaure un fichier depuis la corbeille."""
        return await self._request(
            "POST", f"{_DRIVE_BASE_URL}/files/{file_id}/untrash", access_token,
            params={"supportsAllDrives": str(supports_all_drives).lower()},
        )

    # ── Folders ──────────────────────────────────────────────────────────────

    async def create_folder(
        self,
        access_token: str,
        name: str,
        *,
        parent_id: Optional[str] = None,
        description: Optional[str] = None,
        supports_all_drives: bool = True,
        fields: Optional[str] = "id,name,mimeType,createdTime",
    ) -> dict[str, Any]:
        """Crée un dossier.

        Args:
            name: nom du dossier.
            parent_id: ID du dossier parent (si None, va dans My Drive).
            description: description du dossier.
        """
        metadata: dict[str, Any] = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
        }
        if parent_id:
            metadata["parents"] = [parent_id]
        if description:
            metadata["description"] = description

        return await self._request(
            "POST", f"{_DRIVE_BASE_URL}/files", access_token,
            json=metadata,
            params={
                "supportsAllDrives": str(supports_all_drives).lower(),
                "fields": fields,
            },
        )

    async def list_folder_children(
        self,
        access_token: str,
        folder_id: str,
        *,
        page_token: Optional[str] = None,
        page_size: int = 50,
        fields: Optional[str] = "id,name,mimeType,size,modifiedTime",
        order_by: Optional[str] = "name",
        supports_all_drives: bool = True,
    ) -> dict[str, Any]:
        """Liste les enfants directs d'un dossier.

        Returns:
            Dict avec clé ``files`` (liste) et optionnellement ``nextPageToken``.
        """
        params: dict[str, Any] = {
            "q": f"'{folder_id}' in parents and trashed = false",
            "pageSize": min(page_size, 1000),
            "supportsAllDrives": str(supports_all_drives).lower(),
            "includeItemsFromAllDrives": "true",
        }
        if page_token:
            params["pageToken"] = page_token
        if fields:
            params["fields"] = f"nextPageToken, files({fields})" if "files" not in fields else fields
        if order_by:
            params["orderBy"] = order_by

        return await self._request("GET", f"{_DRIVE_BASE_URL}/files", access_token, params=params)

    # ── Permissions ──────────────────────────────────────────────────────────

    async def list_permissions(
        self,
        access_token: str,
        file_id: str,
        *,
        supports_all_drives: bool = True,
        fields: Optional[str] = "id,type,role,emailAddress",
    ) -> list[dict[str, Any]]:
        """Liste les permissions d'un fichier.

        Returns:
            Liste des permissions (id, type, role, emailAddress).
        """
        data = await self._request(
            "GET", f"{_DRIVE_BASE_URL}/files/{file_id}/permissions", access_token,
            params={
                "supportsAllDrives": str(supports_all_drives).lower(),
                "fields": fields,
            },
        )
        return (data or {}).get("permissions", [])

    async def add_permission(
        self,
        access_token: str,
        file_id: str,
        permission: dict[str, Any],
        *,
        send_notification: bool = True,
        supports_all_drives: bool = True,
        fields: Optional[str] = "id,type,role,emailAddress",
    ) -> dict[str, Any]:
        """Ajoute une permission à un fichier.

        Args:
            permission: objet permission Google Drive, ex:
                ``{"type": "user", "role": "writer", "emailAddress": "a@b.com"}``
                ou ``{"type": "anyone", "role": "reader"}`` (lien partagé).
            send_notification: envoyer une notification email.

        Scopes: ``drive`` (accès complet).
        """
        return await self._request(
            "POST", f"{_DRIVE_BASE_URL}/files/{file_id}/permissions", access_token,
            json=permission,
            params={
                "supportsAllDrives": str(supports_all_drives).lower(),
                "sendNotificationEmail": str(send_notification).lower(),
                "fields": fields,
            },
        )

    async def remove_permission(
        self,
        access_token: str,
        file_id: str,
        permission_id: str,
        *,
        supports_all_drives: bool = True,
    ) -> None:
        """Supprime une permission d'un fichier.

        Scopes: ``drive`` (accès complet).
        """
        await self._request(
            "DELETE",
            f"{_DRIVE_BASE_URL}/files/{file_id}/permissions/{permission_id}",
            access_token,
            params={"supportsAllDrives": str(supports_all_drives).lower()},
        )

    # ── About ────────────────────────────────────────────────────────────────

    async def get_about(
        self,
        access_token: str,
        *,
        fields: Optional[str] = "user,storageQuota,maxUploadSize",
    ) -> dict[str, Any]:
        """Retourne les informations sur l'utilisateur et son espace de stockage.

        Returns:
            Dict avec ``user`` (displayName, emailAddress, ...) et
            ``storageQuota`` (usage, limit, ...).
        """
        return await self._request(
            "GET", f"{_DRIVE_BASE_URL}/about", access_token, params={"fields": fields},
        )
