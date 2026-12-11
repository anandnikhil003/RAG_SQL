"""
schemas.py  -  the SHAPE of the JSON the browser is allowed to send us.

FastAPI checks every incoming request against these classes BEFORE our code runs.
Wrong shape (missing field, bad email, too-short password) -> automatic error 422.
"""

# pydantic does the checking:
#   BaseModel = base class for "what shape should the data have"
#   EmailStr  = a string that must look like an email (needs the email-validator package)
#   Field     = extra rules such as min/max length
from pydantic import BaseModel, EmailStr, Field

# "Literal" = the value must be exactly one of the listed strings.
from typing import Literal


class SignupRequest(BaseModel):
    """JSON from the sign-up form."""

    email: EmailStr                                     # must look like name@domain.com
    password: str = Field(min_length=8, max_length=72)  # 8-72 characters (bcrypt limit)
    node_id: int                                        # id of the division chosen in the dropdown


class LoginRequest(BaseModel):
    """JSON from the login form."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class ChatTurn(BaseModel):
    """One earlier message of the chat, sent back so follow-up questions have context."""

    # ONLY "user" or "assistant". The browser must never be able to send a "system" message:
    # that would let anyone rewrite the agent's rules.
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    """JSON from the chat page."""

    question: str = Field(min_length=1, max_length=1000)
    # Up to 10 earlier turns (5 questions + 5 answers). Older ones are dropped by the frontend.
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)
