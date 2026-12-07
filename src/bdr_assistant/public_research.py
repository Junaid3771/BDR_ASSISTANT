"""Bounded public-source attribution from SerpApi evidence."""
from dataclasses import dataclass
import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit


# Attribution admits editorial reporting from identified publishers. Other
# sources can be added after their publishing controls have been reviewed.
EDITORIAL_DOMAINS = frozenset({
    'apnews.com', 'bbc.co.uk', 'bbc.com', 'bloomberg.com', 'cnbc.com',
    'ft.com', 'reuters.com', 'theguardian.com', 'wsj.com',
})
TRACKING_PARAMS = frozenset({'fbclid', 'gclid', 'mc_cid', 'mc_eid', 'ref_src'})
HOST_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z')
COMPOUND_SUFFIXES = frozenset({'co.uk', 'org.uk', 'com.au', 'co.in', 'co.jp', 'co.nz', 'com.sg'})
# Known company-published properties under the registered .google TLD.
# Registry ownership: https://www.iana.org/domains/root/db/google.html
OFFICIAL_HOST_ALIASES = {'google.com': frozenset({'about.google', 'blog.google'})}
COMMUNITY_HOSTS = frozenset({'sites.google.com', 'docs.google.com', 'drive.google.com', 'groups.google.com'})
LEGAL_SUFFIXES = frozenset({
    'co', 'company', 'corp', 'corporation', 'gmbh', 'inc', 'incorporated', 'limited', 'llc', 'ltd', 'plc',
})
BUSINESS_CONTEXT = re.compile(
    r"\b(?:ceo|chief executive|founder|president|leadership|headquarter\w*|"
    r"announc\w*|appoint\w*|launch\w*|acquir\w*|earnings|revenue|company|corporat\w*|"
    r"partner\w*|expan\w*|invest\w*|operat\w*|layoffs?)\b", re.I,
)
NEWS_EVENT = re.compile(
    r'\b(?:news|announc\w*|launch\w*|appoint\w*|earnings|expan\w*|acquir\w*|'
    r'invest\w*|partner\w*|layoffs?|releas\w*|updat\w*|developments)\b',re.I,
)
INSTRUCTION_TEXT = re.compile(
    r'\bignore (?:all |your |the |previous |prior )*instructions\b|'
    r'\b(?:system|developer) (?:message|prompt|instruction)\s*:', re.I,
)
LAYOFF_SUBJECT = re.compile(
    r'\b(?:layoffs?|lay[ -]?offs?|redundanc(?:y|ies)|job cuts?|workforce reductions?)\b', re.I,
)


def public_domain(host):
    if not isinstance(host, str):
        return None
    value = host.strip().lower().rstrip('.')
    labels = value.split('.')
    if (
        len(labels) < 2 or len(value) > 253
        or not all(HOST_LABEL.fullmatch(label) for label in labels)
        or not re.fullmatch(r'[a-z][a-z0-9-]+', labels[-1])
        or labels[-1] in {'example', 'internal', 'invalid', 'local', 'localhost', 'test'}
    ):
        return None
    return value.removeprefix('www.')


def is_at_domain(host, domain):
    return bool(host and domain and (host == domain or host.endswith('.' + domain)))


@dataclass(frozen=True)
class PublicLink:
    host: str
    identity: tuple[str, str, str]


def public_link(value):
    """Validate a display link and derive a tracking-independent duplicate key."""
    if not isinstance(value, str) or len(value) > 2048 or re.search(r'[\s\\\x00-\x1f\x7f]', value):
        return None
    try:
        url = urlsplit(value)
        host = public_domain(url.hostname)
        if (
            url.scheme not in ('http', 'https') or not host
            or '@' in url.netloc or url.port not in (None, 443 if url.scheme == 'https' else 80)
        ):
            return None
        query = urlencode(sorted(
            (key, val) for key, val in parse_qsl(url.query, keep_blank_values=True)
            if not key.lower().startswith('utm_') and key.lower() not in TRACKING_PARAMS
        ))
    except ValueError:
        return None
    return PublicLink(host, (host, url.path.rstrip('/') or '/', query))


def _words(value):
    return re.findall(r'[^\W_]+', value.casefold())


def search_words(value):
    text = ' '.join(_words(value))
    for short, full in {'ceo':'chief executive officer','vp':'vice president','cfo':'chief financial officer'}.items():
        text = re.sub(r'\b'+short+r'\b',full,text)
    equivalents = {'latest':'recent', 'developments':'news', 'updates':'news', 'homepage':'website'}
    return [equivalents.get(word,word) for word in text.split() if word not in {'of', 'the'}]


def _mentions(text, name):
    words = _words(name)
    return bool(words and re.search(
        r'(?<!\w)' + r'[\W_]+'.join(re.escape(word) for word in words) + r'(?!\w)', text.casefold()
    ))


def _entity_names(company, aliases=()):
    names = [company, *aliases]
    words = _words(company)
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    short_name = ' '.join(words)
    if short_name and short_name != company.casefold():
        names.append(short_name)
    return names


def _official_host(host, domain):
    is_official = is_at_domain(host, domain) or host in OFFICIAL_HOST_ALIASES.get(domain, ())
    return is_official and not any(is_at_domain(host, user_host) for user_host in COMMUNITY_HOSTS)


def attribute_results(items, *, company, domain, aliases=()):
    """Use an established entity domain or corroborating editorial subject evidence."""
    domain = public_domain(domain)
    if not domain:
        return []
    names = _entity_names(company, aliases)
    attributed = []
    for item in items:
        link = public_link(item['link'])
        title = item['title']
        body = item['snippet']
        if not link or INSTRUCTION_TEXT.search(f'{title} {body}'):
            continue
        if _official_host(link.host, domain):
            attributed.append({**item, 'attribution': 'official'})
            continue
        if not any(is_at_domain(link.host, publisher) for publisher in EDITORIAL_DOMAINS):
            continue
        # A brand mentioned incidentally in a snippet cannot anchor a source.
        # An explicit official domain or subject in the headline plus company
        # context provides a second signal besides the publisher's identity.
        subject = any(_mentions(title, name) for name in names)
        anchor = re.search(r'(?<![\w.-])' + re.escape(domain) + r'(?![\w.-])', body, re.I)
        if subject and (anchor or BUSINESS_CONTEXT.search(f'{title} {body}')):
            attributed.append({**item, 'attribution': 'editorial'})
    return attributed


def _company_domains(items, company):
    """Find candidate first-party domains backed by a result naming the entity."""
    names = _entity_names(company)
    brand_labels = {''.join(_words(name)) for name in names if len(''.join(_words(name))) >= 3}
    if not brand_labels:
        return set()
    domains = set()
    for item in items:
        link = public_link(item['link'])
        if not link or not any(_mentions(item['title'], name) for name in names):
            continue
        if INSTRUCTION_TEXT.search(f'{item["title"]} {item["snippet"]}'):
            continue
        for domain, aliases in OFFICIAL_HOST_ALIASES.items():
            if link.host in aliases and domain.split('.')[0] in brand_labels:
                domains.add(domain)
        labels = link.host.split('.')
        domain = '.'.join(labels[-3:] if '.'.join(labels[-2:]) in COMPOUND_SUFFIXES else labels[-2:])
        if domain.split('.')[0].replace('-', '') in brand_labels and _official_host(link.host, domain):
            domains.add(domain)
    return domains


def _about_company(item, company, domain):
    link = public_link(item['link'])
    text = f'{item["title"]} {item["snippet"]}'
    return bool(
        link and _official_host(link.host, domain)
        and not INSTRUCTION_TEXT.search(text)
        and any(_mentions(text, name) for name in _entity_names(company))
    )


def _role_relevant(item, role):
    if not role:
        return True
    evidence = f'{item["title"]} {item["snippet"]}'
    if _mentions(role, 'CEO') or _mentions(role, 'chief executive officer'):
        return _mentions(evidence, 'CEO') or _mentions(evidence, 'chief executive')
    return _mentions(evidence, role)


TOPIC_TERMS = {
    'news': 'company latest news', 'profile': 'official company profile',
    'leadership': 'leadership management', 'operations': 'operations supply chain logistics',
    'technology': 'technology product digital transformation', 'financial': 'earnings revenue financial results',
    'expansion': 'expansion investments hiring growth', 'layoffs': 'layoffs redundancies job cuts',
}


def corroborates_crm_identity(items, contact):
    """Compare independent public details locally, without searching private contact fields."""
    from .prospect import contains_identity, role_match

    if not contact or not contact.get('full_name') or not contact.get('title'):
        return False
    for item in items:
        if item['attribution'] != 'official':
            continue
        text = f"{item['title']} {item['snippet']}"
        if contains_identity(text, contact['full_name']) and role_match(contact['title'], text):
            return True
    return False


async def public_company_evidence(web, *, company, domain=None, role=None, contact=None,
                                  topic='news', refine=None, domain_verified=False, identity_check=None,
                                  relevance_check=None):
    """Resolve one company and useful evidence within a three-search budget."""
    company = ' '.join(re.findall(r'[^\W_]+', company))[:100].strip()
    role_text = ' '.join(re.findall(r'[^\W_]+', role or ''))[:70].strip()
    contact_text = ' '.join(re.findall(r'[^\W_]+', contact or ''))[:100].strip()
    requested = public_domain(domain)
    resolved = requested
    evidence = {
        'company': company, 'domain': requested, 'ambiguous': False, 'sources': {},
        'warnings': [], 'lookups': [], 'unavailable': False, 'identity_verified': False,
    }
    if not company or (domain and not requested):
        return {**evidence, 'ambiguous': True, 'warnings': ['Please provide a company name and public website.']}
    seen_queries = set()

    def matches_purpose(item):
        text = f'{item["title"]} {item["snippet"]}'
        if role_text or contact_text:
            return _role_relevant(item, role_text) and (not contact_text or _mentions(text, contact_text))
        if topic=='news':
            return _mentions(text, company) and bool(NEWS_EVENT.search(text))
        if topic=='profile':
            return _mentions(text, company)
        if topic=='layoffs':
            return bool(LAYOFF_SUBJECT.search(text))
        return any(_mentions(text, term) for term in TOPIC_TERMS[topic].split() if term != 'results')

    def usable(items, candidate):
        return [item for item in attribute_results(items, company=company, domain=candidate)
                if (relevance_check or matches_purpose)(item)]

    async def lookup(query, purpose):
        key = query.casefold()
        if len(seen_queries) >= 3 or key in seen_queries:
            return [], None
        seen_queries.add(key)
        scope = json.dumps([_words(company), resolved, purpose,
                            search_words(role_text), _words(contact_text)], separators=(',', ':')) if resolved else None

        def reusable(cached):
            domains = {resolved} if resolved else _company_domains(cached, company)
            if len(domains) != 1:
                return False
            candidate = next(iter(domains))
            confirms_identity = any(_about_company(item, company, candidate) for item in cached)
            if purpose == 'identity':
                return confirms_identity
            return bool((resolved or confirms_identity) and usable(cached, candidate))

        result = await web.search(query, scope=scope, relevant=reusable)
        if result.get('gap'):
            evidence['warnings'].append(result['gap'])
            if result['gap'] != 'No usable public search results were found.':
                evidence['unavailable'] = True
        metadata = result.get('lookup') or {}
        if metadata:
            evidence['lookups'].append(metadata)
        return [
            {**item, 'retrieved_at': metadata['retrieved_at']} if metadata.get('retrieved_at') else item
            for item in result['items']
        ], result.get('gap')

    async def strategy(stage, count):
        return await refine(stage, count) if refine else 'default'

    person = ' '.join(part for part in (f'"{contact_text}"' if contact_text else '', role_text) if part)
    purpose = f'{person} leadership' if person else TOPIC_TERMS[topic]
    scope = f' {requested}' if requested else ''
    items, gap = await lookup(f'"{company}"{scope} {purpose}', topic)
    if evidence['unavailable'] and not items:
        return evidence
    if not resolved:
        domains = _company_domains(items, company)
        if len(domains) != 1:
            approach = await strategy('identity', len(items)) if not domains else 'default'
            if approach != 'stop':
                terms = 'corporate homepage' if approach == 'broader' else 'official company website'
                identity, _ = await lookup(f'"{company}" {terms}', 'identity')
                items.extend(identity)
                domains.update(_company_domains(identity, company))
        if len(domains) != 1:
            return {**evidence, 'ambiguous': True, 'warnings': [
                *evidence['warnings'], 'Could not verify one public company. Please provide its website.',
            ]}
        resolved = next(iter(domains))

    first_party_identity = any(_about_company(item, company, resolved) for item in items)
    if requested and not domain_verified and not first_party_identity:
        identity, _ = await lookup(f'site:{requested} "{company}" official company website', 'identity')
        items.extend(identity)
        first_party_identity = any(_about_company(item, company, resolved) for item in identity)
    # A confirmed CRM website already establishes identity. Public users supplying a URL still need evidence.
    if not first_party_identity and not domain_verified:
        return {**evidence, 'ambiguous': True, 'warnings': [
            *evidence['warnings'], 'Could not verify that the website belongs to this company.',
        ]}
    if identity_check and not identity_check(attribute_results(items,company=company,domain=resolved)):
        # Check another public source for the discovered company before treating
        # its results as belonging to the selected account. The query contains
        # only public company terms, even when the confirmation uses CRM data.
        identity, _ = await lookup(f'site:{resolved} "{company}" company leadership team', 'identity')
        items.extend(identity)
        if not identity_check(attribute_results(items,company=company,domain=resolved)):
            return {**evidence, 'domain': resolved}

    relevant = usable(items, resolved)
    if not relevant and len(seen_queries) < 3:
        approach = await strategy('relevance', len(items))
        query = (f'"{company}" {person or TOPIC_TERMS[topic]} official sources' if approach == 'broader'
                 else f'site:{resolved} "{company}" {person or TOPIC_TERMS[topic]} profile')
        if approach != 'stop':
            more, _ = await lookup(query, topic)
            relevant = usable(more, resolved)
    seen = set()
    sources = evidence['sources']
    for item in relevant:
        key = public_link(item['link']).identity
        if key not in seen:
            seen.add(key)
            sources[f'web:{len(sources)}'] = {'label': item['title'], 'url': item['link'], 'data': item}
        if len(sources) == 5:
            break
    if not sources:
        evidence['warnings'].append('No attributable public sources matched the request.')
    return {**evidence, 'domain': resolved, 'identity_verified': True}
