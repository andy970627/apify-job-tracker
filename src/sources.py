"""Input parsing and per-ATS fetch + normalization.

Every source here is an official, unauthenticated job-board API that the ATS
vendor publishes so companies can display their open roles. Only published,
public postings are read; recruiter / hiring-manager contact fields are never
copied into the output.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

SUPPORTED_ATS = ('greenhouse', 'lever', 'ashby')


@dataclass(frozen=True)
class CompanyRef:
    ats: str
    slug: str
    region: str = 'global'

    @property
    def key(self) -> str:
        base = f'{self.ats}:{self.slug}'
        return base if self.region == 'global' else f'{base}@{self.region}'

    @property
    def state_key(self) -> str:
        raw = f'{self.ats}-{self.region}-{self.slug}'
        return re.sub(r"[^a-zA-Z0-9!\-_.'()]", '_', raw)[:250]


_SHORTHAND = re.compile(r'^(greenhouse|lever|ashby)\s*:\s*([A-Za-z0-9._-]+)$', re.IGNORECASE)


def parse_company(raw: str) -> CompanyRef:
    """Turn 'greenhouse:stripe' or a careers-page URL into a CompanyRef."""
    s = (raw or '').strip()
    if not s:
        raise ValueError('empty company entry')

    m = _SHORTHAND.match(s)
    if m:
        return CompanyRef(m.group(1).lower(), m.group(2))

    if not re.match(r'^https?://', s, re.IGNORECASE):
        s = 'https://' + s
    u = urlparse(s)
    host = (u.hostname or '').lower()
    parts = [p for p in u.path.split('/') if p]

    if host.endswith('greenhouse.io'):
        if parts[:1] == ['embed']:
            slug = (parse_qs(u.query).get('for') or [''])[0]
        elif host.startswith('boards-api.') and len(parts) >= 3 and parts[1] == 'boards':
            slug = parts[2]
        else:
            slug = parts[0] if parts else ''
        if slug:
            return CompanyRef('greenhouse', slug)

    if host in ('jobs.lever.co', 'jobs.eu.lever.co') and parts:
        return CompanyRef('lever', parts[0], 'eu' if '.eu.' in host else 'global')

    if host == 'jobs.ashbyhq.com' and parts:
        return CompanyRef('ashby', parts[0])

    raise ValueError(
        f'unsupported company entry "{raw}". Use greenhouse:<board>, lever:<site>, ashby:<board> '
        'or a boards.greenhouse.io / jobs.lever.co / jobs.ashbyhq.com URL'
    )


# ---------------------------------------------------------------- text helpers

_TAG = re.compile(r'<[^>]+>')
_BLOCK_TAG = re.compile(r'</?(p|div|br|li|ul|ol|h[1-6]|tr)[^>]*>', re.IGNORECASE)
_EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
_PHONE = re.compile(
    r'(?<![\w$])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{2,4}[\s.-]\d{3,4}[\s.-]\d{3,4}(?![\w])'
)


def html_to_text(value: str | None) -> str:
    if not value:
        return ''
    text = html.unescape(value)  # Greenhouse double-escapes its HTML
    text = _BLOCK_TAG.sub('\n', text)
    text = _TAG.sub('', text)
    text = html.unescape(text)
    text = re.sub(r'[ \t\xa0]+', ' ', text)
    text = re.sub(r'\n\s*\n+', '\n\n', text)
    return text.strip()


def redact_contacts(text: str) -> str:
    """Remove e-mail addresses and phone numbers from free text."""
    text = _EMAIL.sub('[email removed]', text)
    return _PHONE.sub('[phone removed]', text)


def _is_remote(*values: Any) -> bool:
    return any(isinstance(v, str) and 'remote' in v.lower() for v in values)


def _ms_to_iso(ms: Any) -> str | None:
    if not isinstance(ms, (int, float)):
        return None
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat().replace('+00:00', 'Z')


# ---------------------------------------------------------------- normalizers
# Every normalizer returns the same shape. `description` is always plain,
# redacted text; main.py drops it unless the user asked for descriptions.


def normalize_greenhouse(job: dict, ref: CompanyRef) -> dict:
    location = (job.get('location') or {}).get('name')
    departments = [d.get('name') for d in job.get('departments') or [] if d.get('name')]
    offices = [o.get('name') for o in job.get('offices') or [] if o.get('name')]
    return {
        'jobId': str(job.get('id')),
        'title': job.get('title'),
        'company': job.get('company_name') or ref.slug,
        'department': departments[0] if departments else None,
        'team': departments[1] if len(departments) > 1 else None,
        'location': location,
        'offices': offices,
        'isRemote': _is_remote(location, *offices),
        'workplaceType': None,
        'employmentType': None,
        'salary': None,
        'url': job.get('absolute_url'),
        'publishedAt': job.get('first_published'),
        'updatedAt': job.get('updated_at'),
        'description': redact_contacts(html_to_text(job.get('content'))),
    }


def normalize_lever(job: dict, ref: CompanyRef) -> dict:
    cat = job.get('categories') or {}
    location = cat.get('location')
    salary = None
    sr = job.get('salaryRange')
    if isinstance(sr, dict) and (sr.get('min') or sr.get('max')):
        salary = {
            'min': sr.get('min'),
            'max': sr.get('max'),
            'currency': sr.get('currency'),
            'interval': sr.get('interval'),
            'summary': None,
        }
    parts = [job.get('descriptionPlain') or '']
    for lst in job.get('lists') or []:
        parts.append(f"{lst.get('text', '')}\n{html_to_text(lst.get('content'))}")
    parts.append(job.get('additionalPlain') or '')
    workplace = job.get('workplaceType')
    return {
        'jobId': str(job.get('id')),
        'title': job.get('text'),
        'company': ref.slug,
        'department': cat.get('department'),
        'team': cat.get('team'),
        'location': location,
        'offices': cat.get('allLocations') or ([location] if location else []),
        'isRemote': workplace == 'remote' or _is_remote(location),
        'workplaceType': workplace if workplace and workplace != 'unspecified' else None,
        'employmentType': cat.get('commitment'),
        'salary': salary,
        'url': job.get('hostedUrl'),
        'publishedAt': _ms_to_iso(job.get('createdAt')),
        'updatedAt': None,
        'description': redact_contacts('\n\n'.join(p.strip() for p in parts if p and p.strip())),
    }


def normalize_ashby(job: dict, ref: CompanyRef) -> dict:
    location = job.get('location')
    secondary = [s.get('location') for s in job.get('secondaryLocations') or [] if s.get('location')]
    comp = job.get('compensation') or {}
    summary = comp.get('compensationTierSummary') or comp.get('scrapeableCompensationSalarySummary')
    salary = {'min': None, 'max': None, 'currency': None, 'interval': None, 'summary': summary} if summary else None
    return {
        'jobId': str(job.get('id')),
        'title': job.get('title'),
        'company': ref.slug,
        'department': job.get('department'),
        'team': job.get('team'),
        'location': location,
        'offices': [location, *secondary] if location else secondary,
        'isRemote': bool(job.get('isRemote')) or _is_remote(location),
        'workplaceType': job.get('workplaceType'),
        'employmentType': job.get('employmentType'),
        'salary': salary,
        'url': job.get('jobUrl'),
        'publishedAt': job.get('publishedAt'),
        'updatedAt': None,
        'description': redact_contacts(job.get('descriptionPlain') or html_to_text(job.get('descriptionHtml'))),
    }


# ---------------------------------------------------------------- fetching


class SourceError(Exception):
    """A company board could not be read (not found, blocked, malformed)."""


def api_url(ref: CompanyRef) -> str:
    if ref.ats == 'greenhouse':
        return f'https://boards-api.greenhouse.io/v1/boards/{ref.slug}/jobs?content=true'
    if ref.ats == 'lever':
        host = 'api.eu.lever.co' if ref.region == 'eu' else 'api.lever.co'
        return f'https://{host}/v0/postings/{ref.slug}?mode=json'
    if ref.ats == 'ashby':
        return f'https://api.ashbyhq.com/posting-api/job-board/{ref.slug}?includeCompensation=true'
    raise SourceError(f'unknown ATS {ref.ats}')


async def fetch_jobs(client: httpx.AsyncClient, ref: CompanyRef) -> list[dict]:
    """Return normalized, published jobs for one company."""
    url = api_url(ref)
    try:
        resp = await client.get(url)
    except httpx.HTTPError as exc:
        raise SourceError(f'{ref.key}: network error {exc.__class__.__name__}') from exc
    if resp.status_code == 404:
        raise SourceError(f'{ref.key}: job board not found (check the board name)')
    if resp.status_code >= 400:
        raise SourceError(f'{ref.key}: HTTP {resp.status_code} from {ref.ats}')
    try:
        data = resp.json()
    except ValueError as exc:
        raise SourceError(f'{ref.key}: response was not JSON') from exc

    if ref.ats == 'greenhouse':
        if not isinstance(data, dict) or not isinstance(data.get('jobs'), list):
            raise SourceError(f'{ref.key}: unexpected Greenhouse response')
        return [normalize_greenhouse(j, ref) for j in data['jobs']]
    if ref.ats == 'lever':
        if not isinstance(data, list):
            raise SourceError(f'{ref.key}: unexpected Lever response')
        return [normalize_lever(j, ref) for j in data]
    if not isinstance(data, dict) or not isinstance(data.get('jobs'), list):
        raise SourceError(f'{ref.key}: unexpected Ashby response')
    return [normalize_ashby(j, ref) for j in data['jobs'] if j.get('isListed', True)]
