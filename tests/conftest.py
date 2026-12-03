"""Shared pytest configuration and fixtures."""

import pytest


@pytest.fixture
def github_api_base_url() -> str:
    """Return the GitHub API URL used by isolated integration unit tests."""
    return "https://api.github.com"
