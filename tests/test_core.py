import pytest

from src.diff import diff_jobs, make_filter, summarize
from src.sources import (
    CompanyRef,
    html_to_text,
    normalize_ashby,
    normalize_greenhouse,
    normalize_lever,
    parse_company,
    redact_contacts,
)


@pytest.mark.parametrize(
    ('raw', 'expected'),
    [
        ('greenhouse:stripe', CompanyRef('greenhouse', 'stripe')),
        ('  Lever : netflix ', CompanyRef('lever', 'netflix')),
        ('ashby:notion', CompanyRef('ashby', 'notion')),
        ('https://boards.greenhouse.io/stripe/jobs/123', CompanyRef('greenhouse', 'stripe')),
        ('job-boards.greenhouse.io/figma', CompanyRef('greenhouse', 'figma')),
        ('https://boards.greenhouse.io/embed/job_board?for=acme', CompanyRef('greenhouse', 'acme')),
        ('https://boards-api.greenhouse.io/v1/boards/acme/jobs', CompanyRef('greenhouse', 'acme')),
        ('https://jobs.lever.co/leverdemo/abc-123', CompanyRef('lever', 'leverdemo')),
        ('https://jobs.eu.lever.co/acme', CompanyRef('lever', 'acme', 'eu')),
        ('https://jobs.ashbyhq.com/ashby/abc', CompanyRef('ashby', 'ashby')),
    ],
)
def test_parse_company(raw, expected):
    assert parse_company(raw) == expected


@pytest.mark.parametrize('raw', ['', 'https://example.com/careers', 'workday:acme', 'jobs.lever.co/'])
def test_parse_company_rejects(raw):
    with pytest.raises(ValueError):
        parse_company(raw)


def test_state_key_is_safe():
    key = CompanyRef('lever', 'a b/c', 'eu').state_key
    assert key == 'lever-eu-a_b_c'


def test_redact_contacts_keeps_salaries_and_dates():
    text = 'Mail jane.doe@acme.com or call +1 415-555-0199. Pay $120,000 - $150,000. Start 2025-01-15.'
    out = redact_contacts(text)
    assert 'jane.doe' not in out and '555' not in out
    assert '$120,000 - $150,000' in out and '2025-01-15' in out


def test_html_to_text_handles_double_escaped_greenhouse():
    assert html_to_text('&lt;p&gt;Hello &amp;amp; welcome&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;') == 'Hello & welcome\n\nPython'


def test_normalizers_share_one_shape():
    gh = normalize_greenhouse(
        {'id': 1, 'title': 'SWE', 'location': {'name': 'Remote, US'}, 'departments': [{'name': 'Eng'}],
         'offices': [], 'absolute_url': 'u', 'first_published': 'p', 'updated_at': 'x', 'content': '&lt;p&gt;hi&lt;/p&gt;',
         'company_name': 'Stripe'},
        CompanyRef('greenhouse', 'stripe'),
    )
    lv = normalize_lever(
        {'id': 'a', 'text': 'PM', 'categories': {'team': 'Product', 'location': 'NYC', 'commitment': 'Full-time'},
         'workplaceType': 'hybrid', 'hostedUrl': 'u', 'createdAt': 0,
         'salaryRange': {'min': 1, 'max': 2, 'currency': 'USD', 'interval': 'per-year-salary'}},
        CompanyRef('lever', 'x'),
    )
    ab = normalize_ashby(
        {'id': 'b', 'title': 'Designer', 'department': 'Design', 'location': 'Berlin', 'isRemote': True,
         'jobUrl': 'u', 'publishedAt': 'p', 'compensation': {'compensationTierSummary': '€60K – €80K'}},
        CompanyRef('ashby', 'y'),
    )
    assert set(gh) == set(lv) == set(ab)
    assert gh['isRemote'] is True and gh['company'] == 'Stripe' and gh['description'] == 'hi'
    assert lv['salary']['max'] == 2 and lv['publishedAt'] == '1970-01-01T00:00:00Z' and lv['workplaceType'] == 'hybrid'
    assert ab['isRemote'] is True and ab['salary']['summary'] == '€60K – €80K'


def _job(jid, title='SWE', dept='Eng'):
    return {'jobId': jid, 'title': title, 'department': dept, 'team': None, 'location': 'London',
            'offices': ['London'], 'isRemote': False, 'description': 'd'}


def test_diff_baseline_then_changes():
    items, state, baseline = diff_jobs([_job('1'), _job('2')], None, 'T1')
    assert baseline and {i['status'] for i in items} == {'new'}

    items, state2, baseline = diff_jobs([_job('2'), _job('3')], state, 'T2')
    by_id = {i['jobId']: i for i in items}
    assert not baseline
    assert by_id['1']['status'] == 'closed' and by_id['1']['closedAt'] == 'T2' and by_id['1']['lastSeenAt'] == 'T1'
    assert by_id['2']['status'] == 'open' and by_id['2']['firstSeenAt'] == 'T1'
    assert by_id['3']['status'] == 'new'
    assert set(state2['jobs']) == {'2', '3'}
    assert 'description' not in state2['jobs']['2']['snapshot']


def test_diff_ignores_unknown_state_version_and_duplicates():
    items, _, baseline = diff_jobs([_job('1'), _job('1')], {'version': 999, 'jobs': {'x': {}}}, 'T')
    assert baseline and len(items) == 1


def test_filters():
    keep = make_filter({'keywords': ['engineer'], 'locations': ['london']})
    assert keep(_job('1', title='Software Engineer'))
    assert not keep(_job('1', title='Designer'))
    assert make_filter({'remoteOnly': True})({**_job('1'), 'isRemote': True})
    assert not make_filter({'departments': ['sales']})(_job('1'))


def test_summarize():
    s = summarize([
        {'status': 'new', 'department': 'Eng'},
        {'status': 'open', 'department': 'Eng'},
        {'status': 'closed', 'department': None},
    ])
    assert s['totals'] == {'open': 2, 'new': 1, 'closed': 1}
    assert s['byDepartment']['(none)']['closed'] == 1


def test_partial_state_reports_only_undelivered_rows_next_time():
    from src.diff import partial_state

    _, state, _ = diff_jobs([_job('1'), _job('2')], None, 'T1')
    items, new_state, _ = diff_jobs([_job('2'), _job('3'), _job('4')], state, 'T2')
    out = [i for i in items if i['status'] in ('new', 'closed')]  # 3, 4 new; 1 closed
    assert [i['jobId'] for i in out] == ['3', '4', '1']

    saved = partial_state(new_state, state, out[1:])  # only job 3 was delivered
    nxt, _, _ = diff_jobs([_job('2'), _job('3'), _job('4')], saved, 'T3')
    changes = {i['jobId']: i['status'] for i in nxt if i['status'] != 'open'}
    assert changes == {'4': 'new', '1': 'closed'}
