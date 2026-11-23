import math
import os
from dataclasses import asdict
from pathlib import Path

import httpx
from dotenv import load_dotenv

from backend.DataContract.data_contracts import PersonalCashflow

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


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
        data = response.json()
        if response.is_error:
            error = data.get("error", {})
            raise FirebaseError(error.get("message", "Firebase request failed"))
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
        cashflow = None
        cashflow_value = {"nullValue": None}
        if personal_cashflow is not None:
            if isinstance(personal_cashflow, dict):
                personal_cashflow = PersonalCashflow(**personal_cashflow)
            cashflow = asdict(personal_cashflow)
            if any(
                type(value) not in (int, float) or not math.isfinite(value)
                for value in cashflow.values()
            ):
                raise ValueError("PersonalCashflow fields must be finite numbers")
            cashflow_value = {
                "mapValue": {
                    "fields": {key: {"doubleValue": value} for key, value in cashflow.items()}
                }
            }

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
        fields = document["fields"]
        cashflow = None
        if "mapValue" in fields["PersonalCashflow"]:
            cashflow = {
                key: float(next(iter(value.values())))
                for key, value in fields["PersonalCashflow"]["mapValue"]["fields"].items()
            }
        account = {
            "Name": fields["Name"]["stringValue"],
            "Email": fields["Email"]["stringValue"],
            "PersonalCashflow": cashflow,
        }
        return self._session(auth, account)
