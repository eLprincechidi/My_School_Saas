from django import template

register = template.Library()


@register.filter
def cell(obj, path):
    """Resolve a dotted attribute path (calling callables) for generic list tables."""
    val = obj
    for part in path.split("."):
        val = getattr(val, part, None)
        if callable(val):
            val = val()
        if val is None or val == "":
            return "—"
    if val is True:
        return "Yes"
    if val is False:
        return "No"
    return val
