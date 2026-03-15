from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=4, max_length=20)
    password: str = Field(..., min_length=6, max_length=20)


class LoginResponseData(BaseModel):
    token: str


class LoginResponse(BaseModel):
    token: str
