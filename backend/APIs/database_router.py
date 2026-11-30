import logging
from functools import lru_cache

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.Database import FirebaseError, MarketInfo, UserAccount

logger = logging.getLogger(__name__)

from .schemas import (
    AuthSessionResponse,
    GoldInfoResponse,
    LoginRequest,
    PasswordResetRequest,
    PersonalCashflowPatchRequest,
    PersonalCashflowSchema,
    RefreshTokenRequest,
    RegisterRequest,
    StockInfoRequest,
    StockInfoResponse,
    UpdateProfileRequest,
    UserCashflowResponse,
    UserProfileResponse,
)

auth_router = APIRouter(prefix="/api/auth", tags=["Auth"])
user_router = APIRouter(prefix="/api/user", tags=["User"])
market_router = APIRouter(prefix="/api/market", tags=["Market"])

_bearer_scheme = HTTPBearer(auto_error=False)

_FIREBASE_STATUS_BY_CODE = {
    "EMAIL_EXISTS": status.HTTP_409_CONFLICT,
    "ALREADY_EXISTS": status.HTTP_409_CONFLICT,
    "INVALID_LOGIN_CREDENTIALS": status.HTTP_401_UNAUTHORIZED,
    "INVALID_PASSWORD": status.HTTP_401_UNAUTHORIZED,
    "EMAIL_NOT_FOUND": status.HTTP_401_UNAUTHORIZED,
    "USER_NOT_FOUND": status.HTTP_401_UNAUTHORIZED,
    "INVALID_ID_TOKEN": status.HTTP_401_UNAUTHORIZED,
    "INVALID_REFRESH_TOKEN": status.HTTP_401_UNAUTHORIZED,
    "TOKEN_EXPIRED": status.HTTP_401_UNAUTHORIZED,
    "UNAUTHENTICATED": status.HTTP_401_UNAUTHORIZED,
    "USER_DISABLED": status.HTTP_403_FORBIDDEN,
    "PERMISSION_DENIED": status.HTTP_403_FORBIDDEN,
    "INVALID_EMAIL": status.HTTP_400_BAD_REQUEST,
    "MISSING_EMAIL": status.HTTP_400_BAD_REQUEST,
    "MISSING_PASSWORD": status.HTTP_400_BAD_REQUEST,
    "MISSING_REFRESH_TOKEN": status.HTTP_400_BAD_REQUEST,
    "INVALID_GRANT_TYPE": status.HTTP_400_BAD_REQUEST,
    "WEAK_PASSWORD": status.HTTP_400_BAD_REQUEST,
    "OPERATION_NOT_ALLOWED": status.HTTP_400_BAD_REQUEST,
    "INVALID_ARGUMENT": status.HTTP_400_BAD_REQUEST,
    "FAILED_PRECONDITION": status.HTTP_400_BAD_REQUEST,
    "NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "TOO_MANY_ATTEMPTS_TRY_LATER": status.HTTP_429_TOO_MANY_REQUESTS,
    "RESOURCE_EXHAUSTED": status.HTTP_429_TOO_MANY_REQUESTS,
    "UNAVAILABLE": status.HTTP_503_SERVICE_UNAVAILABLE,
    "DEADLINE_EXCEEDED": status.HTTP_504_GATEWAY_TIMEOUT,
}


def _firebase_http_exception(exc: FirebaseError) -> HTTPException:
    message = str(exc)
    code = message.split(":", 1)[0].strip().split(" ", 1)[0].strip()
    if code in _FIREBASE_STATUS_BY_CODE:
        http_status = _FIREBASE_STATUS_BY_CODE[code]
        if http_status >= 403:
            logger.warning("Firebase error (%s -> %s): %s", code, http_status, message)
        return HTTPException(status_code=http_status, detail=message)
    if "connectivity" in message.lower():
        logger.warning("Firebase connectivity error: %s", message)
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=message)
    logger.error("Unmapped Firebase error (-> 502): %s", message)
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message)


def _market_value_http_exception(exc: ValueError) -> HTTPException:
    message = str(exc)
    if "Invalid stock symbol or exchange" in message:
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    if "empty" in message.lower():
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=message)
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=message)


@lru_cache(maxsize=1)
def _build_user_account() -> UserAccount:
    return UserAccount()


@lru_cache(maxsize=1)
def _build_market_info() -> MarketInfo:
    return MarketInfo()


def get_user_account() -> UserAccount:
    try:
        return _build_user_account()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from None


def get_market_info() -> MarketInfo:
    try:
        return _build_market_info()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from None


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> str:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization Bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials.strip()


@auth_router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_account(
    payload: RegisterRequest,
    accounts: UserAccount = Depends(get_user_account),
) -> AuthSessionResponse:
    cashflow = (
        payload.personal_cashflow.model_dump()
        if payload.personal_cashflow is not None
        else None
    )
    try:
        session = await accounts.register(
            name=payload.name,
            email=payload.email,
            password=payload.password,
            personal_cashflow=cashflow,
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return AuthSessionResponse.model_validate(session)


@auth_router.post(
    "/login",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def login_account(
    payload: LoginRequest,
    accounts: UserAccount = Depends(get_user_account),
) -> AuthSessionResponse:
    try:
        session = await accounts.login(email=payload.email, password=payload.password)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return AuthSessionResponse.model_validate(session)


@auth_router.post("/forgot-password", status_code=status.HTTP_200_OK)
async def request_password_reset(
    payload: PasswordResetRequest,
    accounts: UserAccount = Depends(get_user_account),
) -> dict[str, str]:
    try:
        await accounts.send_password_reset_email(payload.email)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return {"message": "Nếu email này đã được đăng ký, bạn sẽ nhận được liên kết đặt lại mật khẩu. Hãy kiểm tra cả thư rác."}


@auth_router.post(
    "/refresh",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_200_OK,
)
async def refresh_session(
    payload: RefreshTokenRequest,
    accounts: UserAccount = Depends(get_user_account),
) -> AuthSessionResponse:
    try:
        session = await accounts.refresh_token(payload.refresh_token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return AuthSessionResponse.model_validate(session)


@user_router.get("/me", response_model=UserProfileResponse)
async def get_current_user(
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> UserProfileResponse:
    try:
        profile = await accounts.get_profile(id_token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return UserProfileResponse.model_validate(profile)


@user_router.patch("/profile", response_model=UserProfileResponse)
async def update_user_profile(
    payload: UpdateProfileRequest,
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> UserProfileResponse:
    kwargs: dict = {}
    if "name" in payload.model_fields_set:
        kwargs["name"] = payload.name
    if "personal_cashflow" in payload.model_fields_set:
        kwargs["personal_cashflow"] = (
            payload.personal_cashflow.model_dump()
            if payload.personal_cashflow is not None
            else None
        )
    try:
        profile = await accounts.update_profile(id_token, **kwargs)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return UserProfileResponse.model_validate(profile)


@user_router.get("/cashflow", response_model=UserCashflowResponse)
async def get_user_cashflow(
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> UserCashflowResponse:
    try:
        data = await accounts.get_personal_cashflow(id_token)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return UserCashflowResponse.model_validate(data)


@user_router.put("/cashflow", response_model=UserProfileResponse)
async def upsert_user_cashflow(
    payload: PersonalCashflowSchema,
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> UserProfileResponse:
    try:
        profile = await accounts.update_personal_cashflow(id_token, payload.model_dump())
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return UserProfileResponse.model_validate(profile)


@user_router.patch("/cashflow", response_model=UserProfileResponse)
async def patch_user_cashflow(
    payload: PersonalCashflowPatchRequest,
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> UserProfileResponse:
    updates = payload.model_dump(exclude_unset=True)
    try:
        profile = await accounts.patch_personal_cashflow(id_token, updates)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return UserProfileResponse.model_validate(profile)


@user_router.delete("/cashflow", response_model=UserProfileResponse)
async def clear_user_cashflow(
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> UserProfileResponse:
    try:
        profile = await accounts.update_personal_cashflow(id_token, None)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    return UserProfileResponse.model_validate(profile)


async def _fetch_or_insert_stock(
    stock_name: str,
    exchange: str,
    market: MarketInfo,
) -> StockInfoResponse:
    try:
        info = await market.get_stock_info(stock_name, exchange=exchange)
    except ValueError as exc:
        raise _market_value_http_exception(exc) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    except httpx.HTTPError as exc:
        logger.warning("Stock market search failed for %s:%s (%s)", exchange, stock_name, type(exc).__name__)
        raise HTTPException(status_code=502, detail="Stock market summary is unavailable.") from None
    return StockInfoResponse(
        stock_name=info.stock_name,
        stock_info=info.stock_info,
        date=info.date,
    )


async def _fetch_or_insert_gold(market: MarketInfo) -> GoldInfoResponse:
    try:
        info = await market.get_gold_info()
    except ValueError as exc:
        raise _market_value_http_exception(exc) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None
    except httpx.HTTPError as exc:
        logger.warning("Gold market search failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Gold market summary is unavailable.") from None
    return GoldInfoResponse(gold_info=info.gold_info)


@market_router.post("/stock", response_model=StockInfoResponse)
async def insert_or_get_stock_info(
    payload: StockInfoRequest,
    market: MarketInfo = Depends(get_market_info),
) -> StockInfoResponse:
    return await _fetch_or_insert_stock(payload.stock_name, payload.exchange, market)


@market_router.get("/stock/{stock_name}", response_model=StockInfoResponse)
async def get_stock_info(
    stock_name: str,
    exchange: str = Query(default="HOSE", min_length=1),
    market: MarketInfo = Depends(get_market_info),
) -> StockInfoResponse:
    return await _fetch_or_insert_stock(stock_name, exchange, market)


@market_router.post("/gold", response_model=GoldInfoResponse)
async def insert_or_get_gold_info(
    market: MarketInfo = Depends(get_market_info),
) -> GoldInfoResponse:
    return await _fetch_or_insert_gold(market)


@market_router.get("/gold", response_model=GoldInfoResponse)
async def get_gold_info(
    market: MarketInfo = Depends(get_market_info),
) -> GoldInfoResponse:
    return await _fetch_or_insert_gold(market)
