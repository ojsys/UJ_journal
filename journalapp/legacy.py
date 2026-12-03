"""Old Django-rendered editorial pages, retired in favour of the React console.

Their addresses still turn up in bookmarks and old emails, so each one now
redirects to the console screen that replaced it. The URL names are kept, so
anything that still reverses them lands in the right place too.
"""
from django.shortcuts import redirect


def to_console(target):
    """A view redirecting to ``/console/<target>``, formatted with the URL's kwargs."""
    def view(request, **kwargs):
        return redirect('/console/' + target.format(**kwargs))
    return view
