# Daily client finder

Every day at 9:00 AM and 8:00 PM India time, GitHub runs `find_leads.py` for free. It looks for new public posts where someone asks for a Python, Flask or web developer, writes a short reply in your name with your site link, and sends you the list on Telegram or by email.

It never messages anyone. You read each post and send the reply yourself, with one tap.

## Where it looks

Out of the box it looks for small paid gigs, like bug fixes, small features and whole small projects:

- **Freelancer.com projects**: people posting fixes and projects for Python, Flask, Django, scraping, automation, HTML, CSS and JavaScript. It skips projects under about $15 and projects that already have more than 50 bids, and lists the ones with the fewest bids first. You bid on Freelancer.com with your own account. The free plan gives 6 bids a month, and Freelancer takes 10% (at least $5) of a fixed-price project you win.
- **Hacker News "Freelancer? Seeking freelancer?"**: people looking for a freelancer. There are few of these, but they often include an email address.

Job boards (full-time and contract jobs) are built in but switched off: Hacker News "Who is hiring?", Remotive, Jobicy, Himalayas and Remote OK. To turn any of them on, add its name to `sources` in `config.json`: `hn_hiring`, `remotive`, `jobicy`, `himalayas` or `remoteok`. Job board listings link back to the board they came from.

Posts older than 3 days are skipped, and each post is sent to you only once.

## Set it up (about 10 minutes)

Pick Telegram, email, or both.

### Option A: Telegram (best on a phone)

1. In Telegram, open **@BotFather**, send `/newbot` and follow the steps. It gives you a token. Keep it private.
2. Open your new bot and send it any message, like `hi`.
3. In a browser, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, with your token in place of `<TOKEN>`. Find `"chat":{"id":` and copy the number after it.

### Option B: Gmail

1. Turn on 2-Step Verification for your Google account.
2. Go to https://myaccount.google.com/apppasswords, create an app password named `client finder`, and copy the 16 letters.

### Add the secrets on GitHub

In the repository, go to **Settings > Secrets and variables > Actions > New repository secret** and add:

| Secret name | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | the chat id number |
| `GMAIL_ADDRESS` | your Gmail address |
| `GMAIL_APP_PASSWORD` | the 16-letter app password |

Add only the pair you chose.

### Run it once now

Go to the **Actions** tab. If GitHub asks, press **I understand my workflows, go ahead and enable them**. Open **Find clients** and press **Run workflow**. A digest arrives within a few minutes when there are matches. If there are none, the run's log says so.

## How you answer a match

- **Post with an email address**: tap **Reply by email**. Your email app opens with the reply written and addressed. Read it, change anything you like, and send.
- **Freelancer.com project**: tap **Open post**, set your price, and paste the bid text from the message. It has no links or phone number, because Freelancer doesn't allow them in bids.
- **Job board post**: tap **Open post** and apply there. The note to paste is in the message.
- **Post with no email**: open the post and reply there with the note in the message.

## Change what it looks for

Edit `finder/config.json`:

- `core_skills`: a post must mention at least one of these.
- `extra_skills`: shown as matches, but not enough alone.
- `ok_locations`: job board locations that you can work from.
- `exclude_patterns`: posts to skip.
- `me.pitch`: the sentence about you in every reply.
- `sources`: which sites to check.
- `freelancer`: search words, the most bids, and the smallest budget for Freelancer.com projects.
- `max_per_run`: the most posts in one digest.
- `max_per_source`: the most posts from one site in one digest.
- `max_age_days`: posts older than this many days are skipped (3 by default).

## Notes

- It runs on GitHub's free plan for public repositories, so it needs no paid service.
- GitHub pauses scheduled runs after 60 days with no activity in the repository. The finder saves `seen.json` after each digest, which counts as activity. If it ever pauses, press **Run workflow** once.
- Tests: `python -m unittest finder/test_find_leads.py`
