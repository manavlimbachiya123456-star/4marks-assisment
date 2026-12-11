from fastapi import APIRouter, Depends, HTTPException

from app import security
from app.config import settings
from app.schemas import LoginRequest, MeResponse, TokenResponse

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest):
    token = security.login(body.email, body.password)
    if token is None:
        raise HTTPException(401, "Wrong email or password")
    return TokenResponse(access_token=token)


@router.get("/me", response_model=MeResponse)
def me(user: security.CurrentUser = Depends(security.current_user)):
    return MeResponse(name=user.name, email=user.email, institute=user.institute_name,
                      planner=settings.planner_name(), today=settings.today().isoformat())
