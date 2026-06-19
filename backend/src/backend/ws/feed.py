"""`feed` channel hub re-export. Subpackage for organizational clarity."""

from backend.ws import FeedHub, get_global_hub

__all__ = ["FeedHub", "get_global_hub"]
