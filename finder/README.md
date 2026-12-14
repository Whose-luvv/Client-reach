# Daily client finder

Every day at 9:00 AM and 8:00 PM India time, GitHub runs `find_leads.py` for free. It looks for new public posts where someone asks for a Python, Flask or web developer, writes a short reply in your name with your site link, and sends you the list on Telegram or by email.

It never messages anyone. You read each post and send the reply yourself, with one tap.

## Where it looks

- **Hacker News "Who is hiring?"**: remote contract, freelance and part-time posts that mention your skills. A new thread starts on the 1st of each month.
- **Hacker News "Freelancer? Seeking freelancer?"**: posts from people looking for a freelancer. This thread is mostly developers offering work, so expect few matches here.
- **Remotive** (remotive.com): remote freelance, contract and part-time software jobs open to anywhere or Asia. Listings link back to Remotive.
- **Jobicy** (jobicy.com): the same kind of remote jobs. Listings link back to Jobicy.

Posts limited to the US, EU, UK or Canada, full-time jobs, and jobs that don't mention a core skill of yours are skipped. Each post is sent to you only once.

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
- **Job board post**: tap **Open post** and apply there. The note to paste is in the message.
- **Post with no email**: open the post and reply there with the note in the message.

## Change what it looks for

Edit `finder/config.json`:

- `core_skills`: a post must mention at least one of these.
- `extra_skills`: shown as matches, but not enough alone.
- `ok_locations`: job board locations that you can work from.
- `exclude_patterns`: posts to skip.
- `me.pitch`: the sentence about you in every reply.
- `max_per_run`: the most posts in one digest.
- `max_age_days`: posts older than this many days are skipped (3 by default).

## Notes

- It runs on GitHub's free plan for public repositories, so it needs no paid service.
- GitHub pauses scheduled runs after 60 days with no activity in the repository. The finder saves `seen.json` after each digest, which counts as activity. If it ever pauses, press **Run workflow** once.
- Tests: `python -m unittest finder/test_find_leads.py`
