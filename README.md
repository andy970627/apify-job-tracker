# ATS Job Change Tracker: Greenhouse, Lever & Ashby

Track the careers pages of the companies you care about. Each run tells you **which jobs were posted and which were taken down since the last run**, with hiring counts per department. Schedule it daily or weekly and you have a hiring-signal feed for sales prospecting, competitor research, investing or a job search.

## Use cases

- **Sales prospecting:** a company that opens five security roles this week is probably shopping for security tools. Get the list of new roles every morning.
- **Recruiting agencies:** see new openings at your target accounts the day they are posted.
- **Investors and analysts:** follow headcount growth by department as a signal of where a company is putting money.
- **Competitor research:** find out which teams and cities your competitors are hiring for.
- **Job search alerts:** watch your dream companies and get only the new roles that match your keywords or location.

## What it does

- Reads the **official public job-board APIs** of Greenhouse, Lever and Ashby. No login, no proxies, no browser.
- Remembers what each company had last time and labels every job `new`, `open` or `closed`.
- Writes a per-company summary (open / new / closed, by department) to the run's key-value store under `SUMMARY`.
- Optional filters: title keywords, departments, locations, remote only.

## Quick start

1. **Try it:** press Start with the example input. It checks three small job boards and returns every open job, each labeled `new` (first run).
2. **Add your companies:** replace the examples with your own boards or careers URLs, plus any filters.
3. **Track changes:** set *Output* to **Only changes**, save the input as a task, and add a daily or weekly schedule. Each run then returns only the jobs posted or closed since the previous run.
4. **Get alerts:** connect the task to Slack, Zapier, Make, or a webhook through Apify integrations to receive new jobs automatically.

## Input

| Field | What to enter |
|---|---|
| Companies | `greenhouse:stripe`, `lever:leverdemo`, `ashby:ashby`, or a careers URL such as `https://boards.greenhouse.io/stripe`, `https://jobs.lever.co/<site>`, `https://jobs.ashbyhq.com/<board>` |
| Output | **All jobs** (every open job with its status, the form's starting value) or **Only changes** (new and closed jobs only, best for schedules; this is the default when you call the API without the field) |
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

## Use with AI agents (MCP)

AI assistants such as Claude, ChatGPT or Cursor can call this Actor as a tool through the [Apify MCP server](https://docs.apify.com/platform/integrations/mcp). Ask in plain language, for example: *"Which jobs did Linear and Discord post or close since yesterday?"* The agent fills in:

- `companies`: an array such as `["ashby:linear", "greenhouse:discord"]` (careers URLs also work);
- `outputMode`: `"changes"` (the API default) for only new and closed jobs, or `"all"` for every open job;
- optional filters `keywords`, `departments`, `locations`, `remoteOnly`.

Keep `stateStoreName` the same between calls so each call compares with the previous one. The run is billed to the token the agent uses, and the per-run spending limit applies, so an agent can't run up an unexpected bill.

## Pricing

Pay per event, with no monthly fee:

- a small fee for each company checked;
- a fee for each job row returned.

The Pricing tab shows the current prices. At the launch prices ($0.001 per company and $0.002 per job row):

| Scenario | Rows | Cost per run |
|---|---|---|
| Example input, first run (3 small boards) | ~70 | about $0.15 |
| 50 companies daily, *Only changes*, ~40 changes per day | 40 | about $0.13 |
| 50 companies, *All jobs*, ~5,000 open jobs | 5,000 | about $10 |

Tip: for daily tracking use *Only changes*, and turn on *Don't output jobs on the first run* to skip paying for the starting snapshot.

If your maximum cost per run is reached, the run stops cleanly. Rows already delivered are not charged again: the next run continues with exactly the rows that were cut off, so nothing is lost or paid twice.

## Data sources and terms

- Greenhouse Job Board API (`boards-api.greenhouse.io`): public, no authentication for reading published jobs. [Docs](https://developers.greenhouse.io/job-board.html)
- Lever Postings API (`api.lever.co`, EU: `api.eu.lever.co`): public postings API. [Docs](https://github.com/lever/postings-api)
- Ashby Job Postings API (`api.ashbyhq.com/posting-api`): public job board API. [Docs](https://developers.ashbyhq.com/docs/public-job-posting-api)

Only jobs that the companies publish publicly are read. No personal data is collected: recruiter or hiring-manager fields are not copied, and contact details are removed from descriptions. You are responsible for using the output in line with applicable law and the terms of the companies whose postings you track.

## FAQ

**Why did my run return no rows?** In *Only changes* mode, no rows means nothing was posted or closed since the previous run with the same tracker name. You still get the per-company summary under `SUMMARY` in the key-value store.

**Do I need a login, cookies or proxies?** No. The Actor reads the public job-board APIs that Greenhouse, Lever and Ashby provide for published jobs.

**How do I find a company's board name?** Open the company's careers page and look at the address. For example, `job-boards.greenhouse.io/discord` means `greenhouse:discord`. You can also paste the full URL.

**My company uses Workday or another ATS.** It isn't supported yet. Open an issue and tell us which ATS and company you need.

**Can I run several separate trackers?** Yes. Give each one its own *Tracker name* and each keeps its own history.

**Is this legal?** The Actor reads only jobs that companies publish on public job-board APIs, and it doesn't collect personal data. Check that your use of the data follows the law where you are.

## Limits

- Up to 500 companies per run, 5 boards fetched in parallel. A run of 10 companies (about 1,500 jobs) takes a few seconds at 256 MB.
- Workday, SmartRecruiters and other ATSs are not supported yet. Tell us in Issues which ones you need.
