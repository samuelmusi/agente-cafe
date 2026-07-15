"""
auth.py
Dependencia de autenticación simple (sin validación real).
Se mantiene para compatibilidad con los routers de actions/.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Header, status
from typing import Optional


async def require_api_key(x_api_key: Optional[str] = Header(None)) -> str:
    """
    Dependencia simple que acepta cualquier API key.
    En producción, validar contra base de datos o variable de entorno.
    """
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta header X-API-Key"
        )
    return x_api_key