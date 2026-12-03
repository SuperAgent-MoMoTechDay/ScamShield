import math
import os
from dataclasses import asdict
from pathlib import Path

import httpx
from dotenv import load_dotenv

from backend.DataContract.data_contracts import PersonalCashflow

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

_UNSET = object()


class FirebaseError(RuntimeError):
    """Firebase rejected an authentication or account request."""


class UserAccount:
    def __init__(
        self,
        api_key: str | None = None,
        project_id: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.api_key = api_key or os.getenv("FIREBASE_API_KEY")
        self.project_id = project_id or os.getenv("FIREBASE_PROJECT_ID")
        if not self.api_key or not self.project_id:
            raise ValueError("Missing FIREBASE_API_KEY or FIREBASE_PROJECT_ID")
        self.timeout = timeout
        self.documents_url = (
            "https://firestore.googleapis.com/v1/projects/"
            f"{self.project_id}/databases/(default)/documents/UserAccount"
        )

    async def _request(self, client: httpx.AsyncClient, method: str, url: str, **kwargs) -> dict:
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.RequestError:
            # Do not propagate request URLs containing the Firebase API key.
            raise FirebaseError("Firebase request failed; check connectivity") from None
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.is_error:
            if isinstance(data, list) and data and isinstance(data[0], dict):
                error = data[0].get("error", {}) if isinstance(data[0].get("error"), dict) else {}
            else:
                error = data.get("error", {}) if isinstance(data, dict) else {}
            error_status = str(error.get("status") or "").strip()
            error_message = str(error.get("message") or "").strip()
            if error_status and error_message and not error_message.startswith(error_status):
                raise FirebaseError(f"{error_status}: {error_message}")
            raise FirebaseError(
                error_message or error_status or f"HTTP_{response.status_code}: Firebase request failed"
            )
        return data

    async def _authenticate(self, client: httpx.AsyncClient, action: str, payload: dict) -> dict:
        return await self._request(
            client,
            "POST",
            f"https://identitytoolkit.googleapis.com/v1/accounts:{action}",
            params={"key": self.api_key},
            json=payload,
        )

    @staticmethod
    def _session(auth: dict, account: dict) -> dict:
        return {
            "uid": auth["localId"],
            "idToken": auth["idToken"],
            "refreshToken": auth["refreshToken"],
            "expiresIn": auth["expiresIn"],
            "account": account,
        }

    @staticmethod
    def _serialize_cashflow(
        personal_cashflow: PersonalCashflow | dict | None,
    ) -> tuple[dict | None, dict]:
        if personal_cashflow is None:
            return None, {"nullValue": None}
        if isinstance(personal_cashflow, dict):
            personal_cashflow = PersonalCashflow(**personal_cashflow)
        cashflow = asdict(personal_cashflow)
        if any(
            type(value) not in (int, float) or not math.isfinite(value) or value < 0
            for value in cashflow.values()
        ):
            raise ValueError("PersonalCashflow fields must be finite, non-negative numbers")
        return cashflow, {
            "mapValue": {
                "fields": {key: {"doubleValue": value} for key, value in cashflow.items()}
            }
        }

    @staticmethod
    def _parse_account(document: dict) -> dict:
        fields = document["fields"]
        cashflow = None
        cf_field = fields.get("PersonalCashflow") or {}
        if "mapValue" in cf_field and "fields" in cf_field["mapValue"]:
            cashflow = {
                key: float(next(iter(value.values())))
                for key, value in cf_field["mapValue"]["fields"].items()
            }
        return {
            "Name": fields["Name"]["stringValue"],
            "Email": fields["Email"]["stringValue"],
            "PersonalCashflow": cashflow,
        }

    async def _lookup_uid(self, client: httpx.AsyncClient, id_token: str) -> str:
        data = await self._authenticate(client, "lookup", {"idToken": id_token})
        users = data.get("users") or []
        if not users or not users[0].get("localId"):
            raise FirebaseError("INVALID_ID_TOKEN")
        return users[0]["localId"]

    async def register(
        self,
        name: str,
        email: str,
        password: str,
        personal_cashflow: PersonalCashflow | dict | None = None,
    ) -> dict:
        name = name.strip()
        if not name:
            raise ValueError("Name must not be empty")
        cashflow, cashflow_value = self._serialize_cashflow(personal_cashflow)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            auth = await self._authenticate(
                client,
                "signUp",
                {"email": email.strip(), "password": password, "returnSecureToken": True},
            )
            account = {"Name": name, "Email": auth["email"], "PersonalCashflow": cashflow}
            try:
                await self._request(
                    client,
                    "POST",
                    self.documents_url,
                    params={"documentId": auth["localId"]},
                    headers={"Authorization": f"Bearer {auth['idToken']}"},
                    json={
                        "fields": {
                            "Name": {"stringValue": name},
                            "Email": {"stringValue": auth["email"]},
                            "PersonalCashflow": cashflow_value,
                        }
                    },
                )
            except FirebaseError:
                # Compensate if profile creation fails after Auth created the user.
                try:
                    await self._authenticate(client, "delete", {"idToken": auth["idToken"]})
                except FirebaseError:
                    raise FirebaseError(
                        "Account profile creation and Auth rollback failed; "
                        "check Firebase Authentication before retrying registration"
                    ) from None
                raise
        return self._session(auth, account)

    async def login(self, email: str, password: str) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            auth = await self._authenticate(
                client,
                "signInWithPassword",
                {"email": email.strip(), "password": password, "returnSecureToken": True},
            )
            document = await self._request(
                client,
                "GET",
                f"{self.documents_url}/{auth['localId']}",
                headers={"Authorization": f"Bearer {auth['idToken']}"},
            )
        return self._session(auth, self._parse_account(document))

    async def send_password_reset_email(self, email: str) -> None:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                await self._request(
                    client,
                    "POST",
                    "https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode",
                    params={"key": self.api_key},
                    headers={"X-Firebase-Locale": "vi"},
                    json={"requestType": "PASSWORD_RESET", "email": email.strip()},
                )
            except FirebaseError as exc:
                # The public response must not reveal whether an email is registered.
                code = str(exc).split(":")[-1].strip().split(" ")[0]
                if code != "EMAIL_NOT_FOUND":
                    raise

    async def refresh_token(self, refresh_token: str) -> dict:
        token = refresh_token.strip()
        if not token:
            raise ValueError("Refresh token must not be empty")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            refreshed = await self._request(
                client,
                "POST",
                "https://securetoken.googleapis.com/v1/token",
                params={"key": self.api_key},
                json={"grant_type": "refresh_token", "refresh_token": token},
            )
            auth = {
                "localId": refreshed["user_id"],
                "idToken": refreshed["id_token"],
                "refreshToken": refreshed["refresh_token"],
                "expiresIn": refreshed["expires_in"],
            }
            document = await self._request(
                client,
                "GET",
                f"{self.documents_url}/{auth['localId']}",
                headers={"Authorization": f"Bearer {auth['idToken']}"},
            )
        return self._session(auth, self._parse_account(document))

    async def get_profile(self, id_token: str) -> dict:
        token = id_token.strip()
        if not token:
            raise ValueError("ID token must not be empty")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            uid = await self._lookup_uid(client, token)
            document = await self._request(
                client,
                "GET",
                f"{self.documents_url}/{uid}",
                headers={"Authorization": f"Bearer {token}"},
            )
        return {"uid": uid, "account": self._parse_account(document)}

    async def update_profile(
        self,
        id_token: str,
        name: str | None = None,
        personal_cashflow: PersonalCashflow | dict | None = _UNSET,
    ) -> dict:
        token = id_token.strip()
        if not token:
            raise ValueError("ID token must not be empty")

        fields: dict[str, dict] = {}
        field_paths: list[str] = []

        if name is not None:
            cleaned_name = name.strip()
            if not cleaned_name:
                raise ValueError("Name must not be empty")
            fields["Name"] = {"stringValue": cleaned_name}
            field_paths.append("Name")

        if personal_cashflow is not _UNSET:
            _, cashflow_value = self._serialize_cashflow(personal_cashflow)
            fields["PersonalCashflow"] = cashflow_value
            field_paths.append("PersonalCashflow")

        if not field_paths:
            raise ValueError("At least one profile field must be provided")

        params = [("updateMask.fieldPaths", path) for path in field_paths]
        params.append(("currentDocument.exists", "true"))

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            uid = await self._lookup_uid(client, token)
            document = await self._request(
                client,
                "PATCH",
                f"{self.documents_url}/{uid}",
                params=params,
                headers={"Authorization": f"Bearer {token}"},
                json={"fields": fields},
            )
        return {"uid": uid, "account": self._parse_account(document)}

    async def update_personal_cashflow(
        self,
        id_token: str,
        personal_cashflow: PersonalCashflow | dict | None,
    ) -> dict:
        return await self.update_profile(id_token, personal_cashflow=personal_cashflow)

    async def get_personal_cashflow(self, id_token: str) -> dict:
        profile = await self.get_profile(id_token)
        return {
            "uid": profile["uid"],
            "personal_cashflow": profile["account"]["PersonalCashflow"],
        }

    async def patch_personal_cashflow(
        self,
        id_token: str,
        updates: dict,
    ) -> dict:
        token = id_token.strip()
        if not token:
            raise ValueError("ID token must not be empty")
        if not isinstance(updates, dict) or not updates:
            raise ValueError("At least one PersonalCashflow field must be provided")

        allowed_fields = set(PersonalCashflow.__dataclass_fields__.keys())
        unknown = set(updates.keys()) - allowed_fields
        if unknown:
            raise ValueError(f"Unknown PersonalCashflow fields: {', '.join(sorted(unknown))}")

        for key, value in updates.items():
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"PersonalCashflow field '{key}' must be a finite, non-negative number")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            uid = await self._lookup_uid(client, token)
            existing_doc = await self._request(
                client,
                "GET",
                f"{self.documents_url}/{uid}",
                headers={"Authorization": f"Bearer {token}"},
            )
            existing_account = self._parse_account(existing_doc)
            existing_cf = existing_account["PersonalCashflow"]
            if existing_cf is None:
                missing = allowed_fields - set(updates.keys())
                if missing:
                    raise ValueError(
                        "PersonalCashflow is not initialized yet; provide all 6 fields: "
                        + ", ".join(sorted(missing))
                    )
                merged = dict(updates)
            else:
                merged = {**existing_cf, **updates}

            _, cashflow_value = self._serialize_cashflow(merged)
            # Reject a stale snapshot if another request edits or clears the map.
            update_time = existing_doc.get("updateTime")
            if not update_time:
                raise FirebaseError("Firestore response is missing the profile update time")
            document = await self._request(
                client,
                "PATCH",
                f"{self.documents_url}/{uid}",
                params=[
                    ("updateMask.fieldPaths", "PersonalCashflow"),
                    ("currentDocument.updateTime", update_time),
                ],
                headers={"Authorization": f"Bearer {token}"},
                json={"fields": {"PersonalCashflow": cashflow_value}},
            )
        return {"uid": uid, "account": self._parse_account(document)}
