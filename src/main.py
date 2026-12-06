"""ATS Job Change Tracker: track new and closed jobs on Greenhouse, Lever and Ashby boards."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx
from apify import Actor

from .diff import diff_jobs, make_filter, partial_state, summarize
from .sources import CompanyRef, SourceError, fetch_jobs, parse_company

MAX_COMPANIES = 500
CONCURRENCY = 5
USER_AGENT = 'apify-ats-job-change-tracker/1.0'

EVENT_COMPANY = 'company-checked'
EVENT_JOB = 'job'


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


async def main() -> None:
    async with Actor:
        inp = await Actor.get_input() or {}
        raw_companies = inp.get('companies') or []
        output_mode = inp.get('outputMode') or 'changes'
        skip_baseline = bool(inp.get('skipBaselineOutput'))
        include_description = bool(inp.get('includeDescription'))
        store_name = (inp.get('stateStoreName') or 'job-tracker-state').strip()
        keep = make_filter(inp)

        # ---- parse and de-duplicate input
        refs: list[CompanyRef] = []
        errors: dict[str, str] = {}
        seen: set[str] = set()
        for raw in raw_companies:
            try:
                ref = parse_company(raw)
            except ValueError as exc:
                errors[str(raw)] = str(exc)
                Actor.log.warning(str(exc))
                continue
            if ref.key not in seen:
                seen.add(ref.key)
                refs.append(ref)
        if len(refs) > MAX_COMPANIES:
            Actor.log.warning(f'Only the first {MAX_COMPANIES} companies are processed in one run.')
            refs = refs[:MAX_COMPANIES]
        if not refs:
            await Actor.set_value('SUMMARY', {'companies': {}, 'errors': errors})
            await Actor.fail(status_message='No valid companies in input. Example: "greenhouse:stripe".')
            return

        # ---- fetch all boards (network only, nothing charged yet)
        sem = asyncio.Semaphore(CONCURRENCY)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30.0), follow_redirects=True, headers={'User-Agent': USER_AGENT}
        ) as client:

            async def fetch(ref: CompanyRef):
                async with sem:
                    try:
                        return ref, await fetch_jobs(client, ref), None
                    except SourceError as exc:
                        return ref, None, str(exc)

            fetched = await asyncio.gather(*(fetch(r) for r in refs))

        # ---- diff, charge, output (sequential so the spending limit is respected exactly)
        store = await Actor.open_key_value_store(name=store_name)
        summary: dict[str, dict] = {}
        stopped_by_limit = False
        pushed_total = 0

        for ref, jobs, err in fetched:
            if err:
                errors[ref.key] = err
                Actor.log.warning(err)
                continue

            charge = await Actor.charge(event_name=EVENT_COMPANY)
            if charge.charged_count < 1 and charge.event_charge_limit_reached:
                stopped_by_limit = True
                break

            now = _now_iso()
            previous = await store.get_value(ref.state_key)
            items, new_state, is_baseline = diff_jobs(jobs, previous, now)

            visible = [it for it in items if keep(it)]
            if output_mode == 'changes':
                out = [it for it in visible if it['status'] in ('new', 'closed')]
            else:
                out = visible
            if is_baseline and skip_baseline:
                out = []

            records = []
            for it in out:
                rec = {**it, 'ats': ref.ats, 'companyKey': ref.key, 'isBaseline': is_baseline, 'checkedAt': now}
                if not include_description:
                    rec.pop('description', None)
                records.append(rec)

            if records:
                result = await Actor.push_data(records, charged_event_name=EVENT_JOB)
                limited = result.event_charge_limit_reached and result.charged_count < len(records)
                pushed_total += result.charged_count if limited else len(records)
                if limited:
                    # Save what was delivered; the next run reports only the rows that were cut off.
                    delivered = max(result.charged_count, 0)
                    await store.set_value(ref.state_key, partial_state(new_state, previous, out[delivered:]))
                    stopped_by_limit = True
                    summary[ref.key] = {
                        **summarize(visible), 'isBaseline': is_baseline, 'partial': True,
                        'deliveredRows': delivered, 'undeliveredRows': len(records) - delivered,
                    }
                    break

            await store.set_value(ref.state_key, new_state)
            summary[ref.key] = {**summarize(visible), 'isBaseline': is_baseline, 'partial': False}

        await Actor.set_value('SUMMARY', {'checkedAt': _now_iso(), 'companies': summary, 'errors': errors})

        done = len(summary)
        msg = f'Checked {done}/{len(refs)} companies, output {pushed_total} jobs'
        if errors:
            msg += f', {len(errors)} input/board errors (see SUMMARY)'
        if stopped_by_limit:
            msg += ('. Stopped early because your maximum cost per run was reached; '
                    'the next run continues with the rows that were not delivered')
        await Actor.set_status_message(msg + '.', is_terminal=True)
