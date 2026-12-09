from orders.attribution import BOT_MARKERS


def language_popup(request):
    match = getattr(request, 'resolver_match', None)
    ua = request.headers.get('User-Agent', '').lower()
    show = (
        request.method == 'GET'
        and match is not None and match.url_name == 'home'
        and 'bk_lang' not in request.COOKIES
        and not any(marker in ua for marker in BOT_MARKERS)
    )
    return {'show_language_popup': show}