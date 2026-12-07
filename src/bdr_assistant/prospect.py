"""Ground prospect identity in user text and current CRM identity metadata."""

from difflib import SequenceMatcher
import re
from urllib.parse import urlsplit

from .contracts import Prospect


def words(value):
    return ' '.join(re.findall(r'[^\W_]+', (value or '').casefold()))


def contains_identity(text, identity):
    clean = words(identity)
    return bool(clean and f' {clean} ' in f' {words(text)} ')


def grounded_prospect(prospect, message, history):
    user_texts = [message, *(item['text'] for item in history if item['role']=='user')]
    supplied = prospect.model_dump() if prospect else {}
    grounded = {
        key:value.strip() for key,value in supplied.items()
        if value and any(contains_identity(text,value) for text in user_texts)
    }
    return Prospect(**grounded) if grounded else None


def company_match(requested, candidate):
    left, right = words(requested).replace(' ',''), words(candidate).replace(' ','')
    return bool(left and right and (left==right or
                min(len(left),len(right))>=5 and SequenceMatcher(None,left,right).ratio()>=.86))


def company_short_name_match(requested, candidate):
    parts = words(candidate).split()
    short = words(requested)
    if len(parts) < 2 or len(parts[0]) < 5 or ' ' in short:
        return False
    first = parts[0]
    if short == first:
        return True
    # Allow one inserted or omitted letter, or an adjacent transposition.
    if len(first) < 7:
        return False
    if abs(len(short) - len(first)) == 1:
        longer, shorter = sorted((first, short), key=len, reverse=True)
        return any(longer[:i] + longer[i + 1:] == shorter for i in range(len(longer)))
    return len(short) == len(first) and any(
        short == first[:i] + first[i:i + 2][::-1] + first[i + 2:]
        for i in range(len(first) - 1)
    )


def domain_name(value):
    try:
        return urlsplit(value if '://' in value else '//'+value).hostname
    except ValueError:
        return None


def role_match(requested, candidate):
    role = words(requested)
    title = words(candidate)
    names = {
        'ceo':'chief executive officer', 'cfo':'chief financial officer',
        'cto':'chief technology officer', 'coo':'chief operating officer',
        'cio':'chief information officer', 'vp':'vice president',
    }
    for short, full in names.items():
        role = re.sub(r'\b'+short+r'\b',full,role)
        title = re.sub(r'\b'+short+r'\b',full,title)
    if role=='chief executive officer' and contains_identity(title,'chief executive'):
        return True
    role = ' '.join(word for word in role.split() if word not in {'of', 'the'})
    title = ' '.join(word for word in title.split() if word not in {'of', 'the'})
    return contains_identity(title,role)


def mentions_candidate(message,candidate):
    identities=[candidate.get(key) for key in ('name','full_name','domain','lead_id')]
    return any(contains_identity(message,value) for value in identities) or any(
        company_short_name_match(token, candidate.get('name')) for token in words(message).split()
    )


def matches_prospect(candidate, prospect):
    if prospect.company and not (
        company_match(prospect.company,candidate.get('name'))
        or company_short_name_match(prospect.company,candidate.get('name'))
    ):
        return False
    if prospect.domain:
        expected = domain_name(prospect.domain)
        if not expected or expected.removeprefix('www.')!=(domain_name(candidate.get('domain') or '') or '').removeprefix('www.'):
            return False
    if prospect.contact and not contains_identity(candidate.get('full_name'),prospect.contact):
        return False
    if prospect.role and not role_match(prospect.role,candidate.get('title')):
        return False
    return True
