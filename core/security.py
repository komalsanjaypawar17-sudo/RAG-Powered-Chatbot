import logging
from typing import List, Dict, Any

logger = logging.getLogger("security")

def verify_tenant_access(document_connection_id: str, request_connection_id: str) -> bool:
    """
    Enforces strict tenant isolation.
    """
    if not document_connection_id or not request_connection_id:
        return False
    return document_connection_id.strip() == request_connection_id.strip()

def check_permissions(user_roles: List[str], chunk_permissions: List[str]) -> bool:
    """
    Validates if user has matching access to the chunk.
    If chunk permissions contains '*', any authenticated user has read access.
    Otherwise, user must share at least one permission/role in common with the chunk.
    """
    if not chunk_permissions:
        # Default fallback: if no permissions are specified, block by default
        return False
        
    if "*" in chunk_permissions or "PUBLIC" in chunk_permissions:
        return True
        
    user_roles_set = {role.upper() for role in user_roles}
    chunk_perm_set = {perm.upper() for perm in chunk_permissions}
    
    # Check if there is any intersection (e.g., ADMIN, legal_read, owner)
    if "ADMIN" in user_roles_set:
        return True
        
    return len(user_roles_set.intersection(chunk_perm_set)) > 0

def filter_authorized_chunks(chunks: List[Dict[str, Any]], connection_id: str, user_roles: List[str]) -> List[Dict[str, Any]]:
    """
    Filters a list of chunks, retaining only those matching tenant isolation and permissions.
    """
    authorized = []
    for chunk in chunks:
        # Check tenant isolation
        chunk_connection_id = chunk.get("connection_id", "")
        if not verify_tenant_access(chunk_connection_id, connection_id):
            logger.warning(
                f"Tenant violation detected! Chunk connection_id '{chunk_connection_id}' "
                f"does not match request connection_id '{connection_id}'."
            )
            continue
            
        # Check permissions
        chunk_perms = chunk.get("permissions", [])
        if isinstance(chunk_perms, str):
            # Parse if comma separated string
            chunk_perms = [p.strip() for p in chunk_perms.split(",") if p.strip()]
            
        if not check_permissions(user_roles, chunk_perms):
            logger.debug(
                f"Permission denied! User roles {user_roles} lack permissions "
                f"for chunk with permissions {chunk_perms}."
            )
            continue
            
        authorized.append(chunk)
    return authorized
