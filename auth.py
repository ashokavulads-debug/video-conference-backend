# auth.py
from datetime import datetime, timedelta
from typing import Optional
from jose import jwt

SECRET_KEY = "mysecretkey"
ALGORITHM = "HS256"

# Dummy function: in real project, verify user credentials here
def get_current_user():
    return {"username": "guest_user"}

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=1)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt
