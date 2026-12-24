# Loretta's Ledger

A local policy publication providing consistent, evidence-based policy briefs for the **City of Olympia** and **Thurston County**, analyzed through a people-first policy lens (subsidiarity, widely held property, family and local economy, skepticism of concentrated power).

Named for Loretta Corcoran, who ran Loretta's Cafe in downtown Olympia until the Olympia Center was built.

---

## How It Works

The software gathers and checks. **A person writes and approves.**

1. **Set up once:** `./ledger icon` puts a Lorettas Ledger icon on your desktop.
2. **Double-click the icon.** It checks for new agendas and opens the review page in your browser.
3. **Pick one item.** Press *Build my packet* to get the documents and a blank outline in one file.
4. **Write the brief** on the review page, or as a file in `content/briefs/` (copy `_template.md`).
5. **Press Approve.** The page lists anything that still needs fixing.
6. **Press Publish approved work.** Nothing goes public before this.
7. **After the vote,** record what happened under *Needs an outcome*.

The same steps from a terminal: `./ledger run`, `./ledger web`, `./ledger push`, `./ledger test`.

## From Your Phone

- **Approve a brief.** Each finished brief in `content/briefs/` opens a GitHub issue with its full text. Reply `approve`, in the app or to the email, and it is published. Anything else you write publishes nothing.
- **Change it first.** Tap *edit the text* in the issue, save, and a new issue arrives. An approval only covers the exact text you were shown.
- **Take one down.** Edit the file and set `approved: false`.
- **Record a vote.** Edit `config/outcomes.yaml`.

Only the repository owner's reply counts, and only on an issue the software opened. The computer brings in phone changes when you open the icon or publish.

## What Can Never Be Published

- Text nobody approved. Editing a brief after approval means it needs approval again.
- A brief that still says NEEDS SOURCE.
- Old template text. Until December 2026, briefs were filled with prewritten paragraphs chosen by keyword. `pipeline/quality.py` recognizes that text and blocks it. Pages that carried it now show a correction.

Approval also checks for a missing ask, a missing source link, a paragraph copied from another brief, a past meeting with no outcome, and a contact last checked more than 60 days ago.

## Where Things Are

| Place | What it holds |
| --- | --- |
| `content/briefs/` | Briefs, notices and letters you write. `approved: true` makes one public |
| `config/outcomes.yaml` | What happened at each vote, with a link to the record |
| `config/contacts.yaml` | Clerks and officials, with the date last checked |
| `content/moved.json` | Old page addresses, so shared links keep working |
| `data/` | The database, packets and weekly backups. Stays on your computer |
| `docs/` | The public site. Built by the software; don't edit by hand |

A GitHub job opens a **Monday list** issue each week with coming agenda items. It cannot change or publish the site.

---

## Upstream Influence Tracking ("Who's Behind This?")

A core feature of Loretta's Ledger is unmasking where local policies originate:
- **State Statutes**: Revised Code of Washington (e.g., Growth Management Act, Shoreline Management Act).
- **State Agencies**: Washington State Department of Commerce, Department of Ecology, Department of Health.
- **Federal Programs & Grants**: HUD Community Development Block Grants, federal environmental mandates.
- **Funding Strings & Precedents**: Matching fund conditions, interlocal agreements, and court rulings.

Every upstream influence is documented with direct citations and links to official records—never speculation or boilerplate.

