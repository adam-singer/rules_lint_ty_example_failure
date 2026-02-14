"""HTTP utility functions using 3rd party libraries."""

import requests
from pydantic import BaseModel, Field

# Expect this to fail linting.
def foo() -> str: return 1

class ApiResponse(BaseModel):
    """Model for API response data."""

    status_code: int = Field(description="HTTP status code")
    content: str = Field(description="Response content")
    success: bool = Field(description="Whether the request was successful")


def fetch_url(url: str) -> ApiResponse:
    """Fetch content from a URL using requests library.

    Args:
        url: The URL to fetch

    Returns:
        ApiResponse with the fetch results
    """
    response = requests.get(url, timeout=10)
    return ApiResponse(
        status_code=response.status_code,
        content=response.text,
        success=response.status_code == 200,
    )


def check_url_status(url: str) -> bool:
    """Check if a URL is accessible.

    Args:
        url: The URL to check

    Returns:
        True if the URL returns a 200 status code
    """
    try:
        response = requests.head(url, timeout=5)
        return response.status_code == 200
    except requests.RequestException:
        return False
