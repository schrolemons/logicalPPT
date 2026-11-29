"""Check four-question witnesses in the storyboard and in extracted slide paragraphs."""
from argument_roles import check as check_roles, screen_mapping
from content_graph import compile_graph
from transition_screen import InputError


def check(talk, profile):
    if talk.get("content_graph", {}).get("mode") != "full" and "argument_map" not in talk:
        return []
    try:
        screen_mapping(talk, compile_graph(talk))
    except (InputError, KeyError, TypeError, AttributeError) as error:
        return str(error).splitlines()
    return []


def check_projection(talk, projection):
    if projection is None or talk.get("argument_map") is None:
        return []
    pages = talk["pages"]
    if len(pages) != len(projection):
        return []  # The caller reports the count mismatch before testing individual slides.
    display = {page["id"]: slide.splitlines() for page, slide in zip(pages, projection)}
    try:
        return check_roles(talk["argument_map"], compile_graph(talk), display)
    except (InputError, KeyError, TypeError, AttributeError) as error:
        return str(error).splitlines()
