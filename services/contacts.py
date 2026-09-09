"""
Google Contacts (People API) — contacts, groupes de contacts, recherche.

`ContactsMixin` est composé dans `GoogleServiceClient` (voir service.py),
jamais instancié seul : il suppose `_request`/`_headers` de `GoogleHTTPMixin`
(_http.py) déjà présents sur `self`.

Scopes requis :
  - contacts.readonly : list_contacts, get_contact, search_contacts,
                        list_contact_groups
  - contacts          : create_contact, update_contact, delete_contact,
                        create_contact_group, delete_contact_group
"""

from __future__ import annotations

from typing import Any, Optional

from .._http import GoogleHTTPMixin

_PEOPLE_BASE_URL = "https://people.googleapis.com/v1"

# Champs standards pour les contacts (noms, emails, téléphones, organisations)
_DEFAULT_PERSON_FIELDS = "names,emailAddresses,phoneNumbers,organizations,metadata"
_DEFAULT_LIST_FIELDS = "nextPageToken,totalItems"
_DEFAULT_GROUP_FIELDS = "resourceName,name,memberCount,groupType"


class ContactsMixin(GoogleHTTPMixin):
    """Nécessite les scopes Google People API appropriés (voir docstring du module).
    Le scope `contacts` couvre toutes les opérations ; `contacts.readonly` suffit
    pour la lecture."""

    # ── Contacts ─────────────────────────────────────────────────────────────

    async def list_contacts(
        self,
        access_token: str,
        *,
        page_token: Optional[str] = None,
        page_size: int = 100,
        person_fields: str = _DEFAULT_PERSON_FIELDS,
        sort_order: str = "LAST_MODIFIED_DESCENDING",
    ) -> dict[str, Any]:
        """Liste les contacts de l'utilisateur authentifié.

        Args:
            page_token: token de pagination.
            page_size: nombre max de contacts par page (1-1000, défaut 100).
            person_fields: champs à retourner sur chaque contact (FieldMask).
                Exemples : ``"names,emailAddresses"``,
                ``"names,emailAddresses,phoneNumbers,organizations"``.
            sort_order: ordre de tri (``"LAST_MODIFIED_DESCENDING"``,
                ``"FIRST_NAME_ASCENDING"``, ``"LAST_NAME_ASCENDING"``).

        Returns:
            Dict avec ``connections`` (liste de Person) et optionnellement
            ``nextPageToken``, ``totalItems``.
        """
        params: dict[str, Any] = {
            "personFields": person_fields,
            "pageSize": min(page_size, 1000),
            "sortOrder": sort_order,
        }
        if page_token:
            params["pageToken"] = page_token

        return await self._request(
            "GET", f"{_PEOPLE_BASE_URL}/people/me/connections", access_token, params=params,
        )

    async def get_contact(
        self,
        access_token: str,
        resource_name: str,
        *,
        person_fields: str = _DEFAULT_PERSON_FIELDS,
    ) -> dict[str, Any]:
        """Récupère les détails d'un contact.

        Args:
            resource_name: nom de la ressource (ex: ``"people/c1234567890"``).
            person_fields: champs à retourner.

        Returns:
            Objet Person avec les données demandées.
        """
        return await self._request(
            "GET", f"{_PEOPLE_BASE_URL}/{resource_name}", access_token,
            params={"personFields": person_fields},
        )

    async def create_contact(
        self,
        access_token: str,
        contact: dict[str, Any],
        *,
        person_fields: str = _DEFAULT_PERSON_FIELDS,
    ) -> dict[str, Any]:
        """Crée un nouveau contact.

        Args:
            contact: objet Person Google People API. Exemple minimal :
                ``{"names": {"givenName": "Jean", "familyName": "Dupont"},
                   "emailAddresses": [{"value": "jean@example.com"}]}``
            person_fields: champs à retourner après création.

        Returns:
            Objet Person du contact créé (avec resourceName, etc.).
        """
        return await self._request(
            "POST", f"{_PEOPLE_BASE_URL}/people:createContact", access_token,
            json=contact, params={"personFields": person_fields},
        )

    async def update_contact(
        self,
        access_token: str,
        resource_name: str,
        contact: dict[str, Any],
        *,
        person_fields: str = _DEFAULT_PERSON_FIELDS,
        update_person_fields: str = "names,emailAddresses,phoneNumbers,organizations",
    ) -> dict[str, Any]:
        """Met à jour un contact existant.

        Args:
            resource_name: nom de la ressource (ex: ``"people/c1234567890"``).
            contact: objet Person avec les champs à modifier.
            person_fields: champs à retourner après mise à jour.
            update_person_fields: champs du body à persister (FieldMask).

        Returns:
            Objet Person mis à jour.
        """
        return await self._request(
            "PATCH", f"{_PEOPLE_BASE_URL}/{resource_name}", access_token,
            json=contact,
            params={
                "personFields": person_fields,
                "updatePersonFields": update_person_fields,
            },
        )

    async def delete_contact(
        self,
        access_token: str,
        resource_name: str,
    ) -> None:
        """Supprime un contact définitivement.

        Args:
            resource_name: nom de la ressource (ex: ``"people/c1234567890"``).
        """
        await self._request(
            "DELETE", f"{_PEOPLE_BASE_URL}/{resource_name}:deleteContact", access_token,
        )

    async def search_contacts(
        self,
        access_token: str,
        query: str,
        *,
        page_size: int = 30,
        read_mask: str = _DEFAULT_PERSON_FIELDS,
    ) -> list[dict[str, Any]]:
        """Recherche dans les contacts de l'utilisateur.

        Args:
            query: terme de recherche (nom, email, téléphone...).
            page_size: nombre max de résultats (1-30, défaut 30).
            read_mask: champs à retourner.

        Returns:
            Liste des Person correspondantes.
        """
        params: dict[str, Any] = {
            "query": query,
            "pageSize": min(page_size, 30),
            "readMask": read_mask,
        }
        data = await self._request(
            "GET", f"{_PEOPLE_BASE_URL}/people:searchContacts", access_token, params=params,
        )
        return (data or {}).get("results", [])

    # ── Groupes de contacts ──────────────────────────────────────────────────

    async def list_contact_groups(
        self,
        access_token: str,
        *,
        page_token: Optional[str] = None,
        page_size: int = 100,
    ) -> dict[str, Any]:
        """Liste les groupes de contacts de l'utilisateur.

        Returns:
            Dict avec ``contactGroups`` (liste) et optionnellement
            ``nextPageToken``, ``totalItems``.
        """
        params: dict[str, Any] = {"pageSize": min(page_size, 100)}
        if page_token:
            params["pageToken"] = page_token

        return await self._request(
            "GET", f"{_PEOPLE_BASE_URL}/contactGroups", access_token, params=params,
        )

    async def get_contact_group(
        self,
        access_token: str,
        resource_name: str,
    ) -> dict[str, Any]:
        """Récupère les détails d'un groupe de contacts.

        Args:
            resource_name: nom de la ressource (ex: ``"contactGroups/abc123"``).
        """
        return await self._request(
            "GET", f"{_PEOPLE_BASE_URL}/{resource_name}", access_token,
        )

    async def create_contact_group(
        self,
        access_token: str,
        name: str,
        *,
        group_type: str = "USER_CONTACT",
    ) -> dict[str, Any]:
        """Crée un groupe de contacts.

        Args:
            name: nom du groupe.
            group_type: ``"USER_CONTACT"`` ou ``"SYSTEM_CONTACT_GROUP"``.

        Returns:
            Objet ContactGroup créé.
        """
        body = {"contactGroup": {"name": name, "groupType": group_type}}
        return await self._request(
            "POST", f"{_PEOPLE_BASE_URL}/contactGroups", access_token, json=body,
        )

    async def delete_contact_group(
        self,
        access_token: str,
        resource_name: str,
        *,
        delete_contacts: bool = False,
    ) -> None:
        """Supprime un groupe de contacts.

        Args:
            resource_name: nom de la ressource (ex: ``"contactGroups/abc123"``).
            delete_contacts: si True, supprime aussi les contacts du groupe.
        """
        await self._request(
            "DELETE", f"{_PEOPLE_BASE_URL}/{resource_name}", access_token,
            params={"deleteContacts": str(delete_contacts).lower()},
        )

    async def add_to_contact_group(
        self,
        access_token: str,
        group_resource_name: str,
        contact_resource_names: list[str],
    ) -> dict[str, Any]:
        """Ajoute des contacts à un groupe.

        Args:
            group_resource_name: ex ``"contactGroups/abc123"``.
            contact_resource_names: liste de ``"people/c123..."``.
        """
        body = {
            "resourceNamesToAdd": contact_resource_names,
            "resourceNamesToRemove": [],
        }
        return await self._request(
            "POST",
            f"{_PEOPLE_BASE_URL}/{group_resource_name}/members:modify",
            access_token, json=body,
        )

    async def remove_from_contact_group(
        self,
        access_token: str,
        group_resource_name: str,
        contact_resource_names: list[str],
    ) -> dict[str, Any]:
        """Retire des contacts d'un groupe.

        Args:
            group_resource_name: ex ``"contactGroups/abc123"``.
            contact_resource_names: liste de ``"people/c123..."``.
        """
        body = {
            "resourceNamesToAdd": [],
            "resourceNamesToRemove": contact_resource_names,
        }
        return await self._request(
            "POST",
            f"{_PEOPLE_BASE_URL}/{group_resource_name}/members:modify",
            access_token, json=body,
        )
