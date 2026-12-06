"""Change detection between two runs, plus output filters and summaries."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

STATE_VERSION = 1

# Fields kept in the stored snapshot (no description, to keep state small).
SNAPSHOT_FIELDS = (
    'jobId', 'title', 'company', 'department', 'team', 'location', 'offices', 'isRemote',
    'workplaceType', 'employmentType', 'salary', 'url', 'publishedAt', 'updatedAt',
)


def diff_jobs(
    current: list[dict],
    previous_state: dict | None,
    now_iso: str,
) -> tuple[list[dict], dict, bool]:
    """Compare current jobs with the stored state.

    Returns (items, new_state, is_baseline). Each item is a job dict with
    status 'new' | 'open' | 'closed' and firstSeenAt / lastSeenAt.
    A baseline run (no previous state) marks every job 'new'.
    """
    prev_jobs: dict[str, dict] = {}
    is_baseline = True
    if isinstance(previous_state, dict) and previous_state.get('version') == STATE_VERSION:
        prev_jobs = previous_state.get('jobs') or {}
        is_baseline = False

    items: list[dict] = []
    new_jobs: dict[str, dict] = {}
    seen: set[str] = set()

    for job in current:
        jid = job['jobId']
        if jid in seen:
            continue
        seen.add(jid)
        prev = prev_jobs.get(jid)
        first_seen = prev['firstSeenAt'] if prev else now_iso
        status = 'open' if prev else 'new'
        items.append({**job, 'status': status, 'firstSeenAt': first_seen, 'lastSeenAt': now_iso, 'closedAt': None})
        new_jobs[jid] = {
            'firstSeenAt': first_seen,
            'lastSeenAt': now_iso,
            'snapshot': {k: job.get(k) for k in SNAPSHOT_FIELDS},
        }

    for jid, prev in prev_jobs.items():
        if jid in seen:
            continue
        snap = prev.get('snapshot') or {'jobId': jid}
        items.append({
            **snap,
            'description': None,
            'status': 'closed',
            'firstSeenAt': prev.get('firstSeenAt'),
            'lastSeenAt': prev.get('lastSeenAt'),
            'closedAt': now_iso,
        })

    new_state = {'version': STATE_VERSION, 'updatedAt': now_iso, 'jobs': new_jobs}
    return items, new_state, is_baseline


def _norm_list(values: Any) -> list[str]:
    if not values:
        return []
    return [v.strip().lower() for v in values if isinstance(v, str) and v.strip()]


def make_filter(inp: dict):
    """Build a predicate from the user's filters (all case-insensitive substrings)."""
    keywords = _norm_list(inp.get('keywords'))
    departments = _norm_list(inp.get('departments'))
    locations = _norm_list(inp.get('locations'))
    remote_only = bool(inp.get('remoteOnly'))

    def keep(job: dict) -> bool:
        title = (job.get('title') or '').lower()
        if keywords and not any(k in title for k in keywords):
            return False
        if departments:
            dept = f"{job.get('department') or ''} {job.get('team') or ''}".lower()
            if not any(d in dept for d in departments):
                return False
        if locations:
            loc = ' '.join([job.get('location') or '', *(job.get('offices') or [])]).lower()
            if not any(l in loc for l in locations):
                return False
        if remote_only and not job.get('isRemote'):
            return False
        return True

    return keep


def summarize(items: list[dict]) -> dict:
    """Counts per status and per department for one company."""
    totals = {'open': 0, 'new': 0, 'closed': 0}
    by_dept: dict[str, dict[str, int]] = defaultdict(lambda: {'open': 0, 'new': 0, 'closed': 0})
    for it in items:
        st = it['status']
        dept = it.get('department') or '(none)'
        if st == 'closed':
            totals['closed'] += 1
            by_dept[dept]['closed'] += 1
        else:
            totals['open'] += 1  # 'open' counts every currently listed job, new ones included
            by_dept[dept]['open'] += 1
            if st == 'new':
                totals['new'] += 1
                by_dept[dept]['new'] += 1
    return {'totals': totals, 'byDepartment': dict(sorted(by_dept.items()))}


def partial_state(new_state: dict, previous_state: dict | None, unpushed: list[dict]) -> dict:
    """State to save when only part of a company's output could be delivered.

    Delivered rows are treated as reported. Rows that were not delivered keep
    their previous state, so the next run reports exactly those again:
    an undelivered 'new' job stays unknown, an undelivered 'closed' job stays listed.
    """
    prev_jobs = (previous_state.get('jobs') or {}) if isinstance(previous_state, dict) else {}
    jobs = dict(new_state['jobs'])
    for it in unpushed:
        jid = it['jobId']
        if it['status'] == 'new':
            jobs.pop(jid, None)
        elif it['status'] == 'closed' and jid in prev_jobs:
            jobs[jid] = prev_jobs[jid]
    return {**new_state, 'jobs': jobs}
