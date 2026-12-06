# ATS Job Change Tracker: Greenhouse, Lever & Ashby

Track the careers pages of the companies you care about. Each run tells you **which jobs were posted and which were taken down since the last run**, with hiring counts per department. Schedule it daily or weekly and you have a hiring-signal feed for sales prospecting, competitor research, investing or a job search.

## What it does

- Reads the **official public job-board APIs** of Greenhouse, Lever and Ashby. No login, no proxies, no browser.
- Remembers what each company had last time and labels every job `new`, `open` or `closed`.
- Writes a per-company summary (open / new / closed, by department) to the run's key-value store under `SUMMARY`.
- Optional filters: title keywords, departments, locations, remote only.

## Input

| Field | What to enter |
|---|---|
| Companies | `greenhouse:stripe`, `lever:leverdemo`, `ashby:ashby`, or a careers URL such as `https://boards.greenhouse.io/stripe`, `https://jobs.lever.co/<site>`, `https://jobs.ashbyhq.com/<board>` |
| Output | **Only changes** (default) or **All jobs** |
| Don't output jobs on the first run | Record the starting point without paying for every job on run one |
| Filters | Title keywords, departments, locations, remote only |
| Include job description | Plain text. E-mail addresses and phone numbers are removed |
| Tracker name | Separate history per name, so you can run several independent trackers |

**First run:** there is nothing to compare with yet, so every job comes back as `new` and `isBaseline: true`. Turn on *Don't output jobs on the first run* if you only want real changes.

**Finding the board name:** open the company's job page. If the address contains `greenhouse.io/<name>`, `jobs.lever.co/<name>` or `jobs.ashbyhq.com/<name>`, that `<name>` is what you need. Pasting the whole URL also works.

## Output

One row per job:

```json
{
  "status": "new",
  "company": "Stripe",
  "companyKey": "greenhouse:stripe",
  "ats": "greenhouse",
  "jobId": "8138044",
  "title": "Account Executive, AI Sales",
  "department": "Account Executives (AI)",
  "team": null,
  "location": "San Francisco, CA",
  "offices": ["US"],
  "isRemote": false,
  "workplaceType": null,
  "employmentType": null,
  "salary": null,
  "url": "https://stripe.com/jobs/search?gh_jid=8138044",
  "publishedAt": "2026-09-18T13:27:51-04:00",
  "updatedAt": "2026-11-19T12:12:23-05:00",
  "firstSeenAt": "2026-12-06T06:50:38Z",
  "lastSeenAt": "2026-12-06T06:50:38Z",
  "closedAt": null,
  "isBaseline": false,
  "checkedAt": "2026-12-06T06:50:38Z"
}
```

`salary` is filled only when the company publishes it (Lever salary ranges, Ashby compensation summaries). Closed jobs keep the details from the last time they were seen and get a `closedAt` time.

## Pricing

Pay per event: a small fee for each company checked and a fee for each job row returned. See the Pricing tab for current prices. In *Only changes* mode you pay only for jobs that changed, so a daily check of a stable company costs very little. If your maximum cost per run is reached, the run stops cleanly. Rows already delivered are not charged again: the next run continues with exactly the rows that were cut off, so nothing is lost or paid twice.

## Data sources and terms

- Greenhouse Job Board API (`boards-api.greenhouse.io`): public, no authentication for reading published jobs. [Docs](https://developers.greenhouse.io/job-board.html)
- Lever Postings API (`api.lever.co`, EU: `api.eu.lever.co`): public postings API. [Docs](https://github.com/lever/postings-api)
- Ashby Job Postings API (`api.ashbyhq.com/posting-api`): public job board API. [Docs](https://developers.ashbyhq.com/docs/public-job-posting-api)

Only jobs that the companies publish publicly are read. No personal data is collected: recruiter or hiring-manager fields are not copied, and contact details are removed from descriptions. You are responsible for using the output in line with applicable law and the terms of the companies whose postings you track.

## Limits

- Up to 500 companies per run, 5 boards fetched in parallel. A run of 10 companies (about 1,500 jobs) takes a few seconds at 256 MB.
- Workday, SmartRecruiters and other ATSs are not supported yet. Tell us in Issues which ones you need.
