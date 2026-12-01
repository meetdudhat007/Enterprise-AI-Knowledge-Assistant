"""Domain and HTTP exception helpers."""

from fastapi import HTTPException, status


def unauthorized_error(detail: str = "Authentication required.") -> HTTPException:
    """Return a 401 Unauthorized HTTP exception."""
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


def forbidden_error(detail: str = "You do not have permission to perform this action.") -> HTTPException:
    """Return a 403 Forbidden HTTP exception."""
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def not_found_error(detail: str = "Requested resource was not found.") -> HTTPException:
    """Return a 404 Not Found HTTP exception."""
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def conflict_error(detail: str) -> HTTPException:
    """Return a 409 Conflict HTTP exception."""
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def bad_request_error(detail: str) -> HTTPException:
    """Return a 400 Bad Request HTTP exception."""
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)
