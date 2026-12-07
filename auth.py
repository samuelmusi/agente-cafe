"""
auth.py v4.0
Dependencia de autenticación para proteger endpoints sensibles.
Valida API key contra configuración.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, Header, status
from typing import Optional

from config.settings import settings


async def require_api_key(x_api_key: Optional[str] = Header(None)) -> str:
    """
    Dependencia que valida la API key contra AGENT_API_KEY.
    Protege endpoints sensibles de acceso no autorizado.
    """
    if not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Falta header X-API-Key"
        )
    
    if not settings.agent_api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AGENT_API_KEY no configurado en servidor"
        )
    
    if x_api_key != settings.agent_api_key:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API key inválida"
        )
    
    return x_api_key