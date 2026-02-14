"""Unit tests for http_utils module."""

from unittest.mock import Mock, patch

import requests

# Expect this to fail.
def foo() -> int: return 1