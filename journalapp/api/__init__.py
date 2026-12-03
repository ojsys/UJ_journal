"""JSON API consumed by the React frontend (``frontend/``).

Session-authenticated and CSRF-protected: the React app is served from the same
origin as Django, so it rides on the normal login cookie. Journal-scoped access
reuses ``journalapp.permissions`` so the API and the legacy views agree on who
may do what.
"""
