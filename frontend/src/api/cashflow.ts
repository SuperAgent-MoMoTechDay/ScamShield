import {
  AuthApiError,
  getCurrentUser,
  refreshAuthSession,
  requestJson,
  type AuthSession,
  type PersonalCashflowPayload,
  type UserProfileResponse,
} from "./auth";

export interface UserCashflowResponse {
  uid: string;
  personal_cashflow: PersonalCashflowPayload | null;
}

export async function getUserCashflow(
  idToken: string
): Promise<UserCashflowResponse> {
  try {
    return await requestJson<UserCashflowResponse>("/api/user/cashflow", {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
    });
  } catch (err) {
    if (err instanceof AuthApiError && err.status === 405) {
      const profile = await getCurrentUser(idToken);
      return {
        uid: profile.uid,
        personal_cashflow: profile.account.PersonalCashflow,
      };
    }
    throw err;
  }
}

export async function updateUserCashflow(
  idToken: string,
  cashflow: PersonalCashflowPayload
): Promise<UserProfileResponse> {
  return requestJson<UserProfileResponse>("/api/user/cashflow", {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${idToken.trim()}`,
    },
    body: JSON.stringify(cashflow),
  });
}

export async function patchUserCashflow(
  idToken: string,
  updates: Partial<PersonalCashflowPayload>
): Promise<UserProfileResponse> {
  return requestJson<UserProfileResponse>("/api/user/cashflow", {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${idToken.trim()}`,
    },
    body: JSON.stringify(updates),
  });
}

export async function deleteUserCashflow(
  idToken: string
): Promise<UserProfileResponse> {
  return requestJson<UserProfileResponse>("/api/user/cashflow", {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${idToken.trim()}`,
    },
  });
}

export async function executeWithTokenRefresh<T>(
  session: AuthSession,
  action: (idToken: string) => Promise<T>
): Promise<{ data: T; session: AuthSession }> {
  try {
    const data = await action(session.idToken);
    return { data, session };
  } catch (err) {
    if (
      err instanceof AuthApiError &&
      err.status === 401 &&
      session.refreshToken
    ) {
      const refreshed = await refreshAuthSession(session.refreshToken);
      const data = await action(refreshed.idToken);
      return { data, session: refreshed };
    }
    throw err;
  }
}
