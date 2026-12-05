from urllib.parse import parse_qsl, urlencode

from flask import abort, redirect, request, url_for
from werkzeug.datastructures import MultiDict


PAGE_SIZES = ('10', '20', 'all')
ALL_LIMIT = 50
NUMBERED_LIMIT = 5000
LIST_ARGUMENTS = ('sort', 'match', 'keywords', 'category', 'status', 'page', 'per_page')


def page_options():
    raw_page = request.args.get('page', '1')
    size = request.args.get('per_page', PAGE_SIZES[0])
    if not (1 <= len(raw_page) <= 12 and raw_page.isascii() and raw_page.isdecimal()
            and int(raw_page) > 0 and size in PAGE_SIZES):
        abort(400, description='Choose a positive page number and a supported page size.')
    return int(raw_page), size


class Pagination:
    sizes = PAGE_SIZES
    all_limit = ALL_LIMIT

    def __init__(self, options, total):
        requested, self.size = options
        self.total = total
        self.shown = min(total, ALL_LIMIT if self.size == 'all' else NUMBERED_LIMIT)
        self.limit = ALL_LIMIT if self.size == 'all' else int(self.size)
        self.last = max(1, (self.shown + self.limit - 1) // self.limit)
        self.number = min(requested, self.last)
        self.offset = (self.number - 1) * self.limit

    @property
    def links(self):
        numbers = sorted({1, self.last} | set(range(max(1, self.number - 1), min(self.last, self.number + 1) + 1)))
        previous = 0
        for number in numbers:
            if number > previous + 1:
                yield None
            yield number
            previous = number


def get_page(collection, query, order, options, projection=None):
    # A status change or expiry can remove the last page between count and fetch.
    for _ in range(2):
        pagination = Pagination(options, collection.count_documents(query))
        if not pagination.total:
            return [], pagination
        limit = min(pagination.limit, pagination.shown - pagination.offset)
        records = list(collection.find(query, projection).sort(order).skip(pagination.offset).limit(limit))
        if records or not pagination.offset:
            break
    return records, pagination


def list_query(filters, pagination):
    return urlencode({**filters, **({'page': pagination.number} if pagination else {})}, doseq=True)


def return_to_list(endpoint):
    raw = request.form.get('return_query', '')
    if not raw or len(raw) > 2048:
        return redirect(url_for(endpoint))
    try:
        values = MultiDict(parse_qsl(raw, max_num_fields=20))
    except ValueError:
        return redirect(url_for(endpoint))
    return redirect(url_for(endpoint, **{key: values.getlist(key) for key in LIST_ARGUMENTS if key in values}))
