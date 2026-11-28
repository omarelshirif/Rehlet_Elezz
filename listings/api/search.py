"""Text search that reads Arabic the way people type it: "اشبيليه" finds "إشبيلية"."""
from django.db import NotSupportedError, connection
from django.db.models import CharField, Lookup, Q, TextField

# Letters people write one for the other, the same ones matcher.norm_text folds together.
LETTER_FAMILIES = ("اأإآ", "ةه", "ىي")
FAMILY_OF = {letter: family for family in LETTER_FAMILIES for letter in family}
GLOB_SPECIAL = "*?["


@CharField.register_lookup
@TextField.register_lookup
class Glob(Lookup):
    """SQLite's GLOB: unlike LIKE it takes a set of letters at one place ("[أإآا]")."""

    lookup_name = 'glob'

    def as_sql(self, compiler, connection):
        raise NotSupportedError('GLOB is SQLite only')

    def as_sqlite(self, compiler, connection):
        lhs, lhs_params = self.process_lhs(compiler, connection)
        rhs, rhs_params = self.process_rhs(compiler, connection)
        return f'{lhs} GLOB {rhs}', [*lhs_params, *rhs_params]


def spelling_pattern(query):
    """A GLOB pattern for text holding the query in any spelling of its letters, or None when
    none of its letters has another spelling."""
    if not any(letter in FAMILY_OF for letter in query):
        return None
    parts = []
    for letter in query:
        if letter in FAMILY_OF:
            parts.append(f'[{FAMILY_OF[letter]}]')
        else:
            parts.append(f'[{letter}]' if letter in GLOB_SPECIAL else letter)
    return f"*{''.join(parts)}*"


def text_q(query, fields, long_fields=()):
    """A condition: one of the fields holds the query. `fields` are short ones (a name, a
    title, a district) and are read in any spelling. `long_fields` (a description) are read
    as typed only: reading them in any spelling took a search of the public list from 100 ms
    to 230 (measured, 42 thousand listings) for 11 more results in 443."""
    query = query.strip()
    pattern = spelling_pattern(query) if connection.vendor == 'sqlite' else None
    # GLOB tells Latin capitals from small letters, so a query with any keeps the plain search too.
    has_latin = any(letter.isascii() and letter.isalpha() for letter in query)
    found = Q()
    for field in fields:
        if pattern is None or has_latin:
            found |= Q(**{f'{field}__icontains': query})
        if pattern is not None:
            found |= Q(**{f'{field}__glob': pattern})
    for field in long_fields:
        found |= Q(**{f'{field}__icontains': query})
    return found
