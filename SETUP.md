# Think Like Me — one-time setup (about 30 minutes, $0)

After this, everything runs by itself:

| When | What happens | Who |
| --- | --- | --- |
| Every day 12:00 AM – 8:00 PM Eastern | 10 new puzzles on `challenge.html` with a live leaderboard | Automatic |
| Every day ~8:20 PM Eastern | Email to you with the winner, player count, and any problems | Automatic |
| Every day ~7 PM Eastern | Email with today's Short attached + YouTube title/description + Instagram caption | Automatic |
| Every day at 8 PM, 2 minutes | Post the Short on YouTube and Instagram from your phone | **You** |
| Every Sunday morning | Next week's puzzles are picked, plus a private preview of the week's Shorts | Automatic |
| Every Monday ~8:20 PM | The same email also names last week's Ranked Puzzle Rush winner | Automatic |
| When someone wins | Daily Challenge: email a 50%-off coupon. Weekly Rush: book their free 60-minute lesson | **You** |

Everything uses free tiers: GitHub Pages, GitHub Actions (free for public repos), Supabase Free, Gmail, and FormSubmit.

---

## 1. Put the files on GitHub

Upload everything in this folder to your `Thinklikeme` repository, replacing the old files. The old `Challenge.html`, `mainpuzzle.html`, `js/main.js` and `js/puzzles.js` are no longer used, so delete them.

## 2. Gmail app password (for sign-in codes and robot emails)

1. Your Google account → **Security** → turn on **2-Step Verification** if it's off.
2. Search for **App passwords** in your Google account settings → create one called `Think Like Me`. Copy the 16-letter password.

## 3. Create the free database (Supabase)

1. Go to **supabase.com** → *Start your project* → sign in with GitHub.
2. *New project*: name `thinklikeme`, pick a strong database password (save it somewhere), region **Canada (Central)** or **East US**. Plan: **Free**.
3. When it's ready, open **SQL Editor** → *New query*. Paste all of `supabase/schema.sql` and press **Run**. You should see "Success. No rows returned".
4. Open **Project Settings → API** (or *Data API*). Copy these three values:
   - **Project URL**, e.g. `https://abcd1234.supabase.co`
   - **anon public** key (long text starting with `eyJ…`). This one is safe to put on the website.
   - **service_role** key. **Keep this one secret.** It only goes into GitHub secrets (step 6), never into the website.

## 4. Turn on sign-up with a 6-digit email code

Players register with their email and a 6-digit code (no password). Supabase sends the code through your Gmail.

1. **Authentication → Emails → SMTP Settings** → turn on **Enable custom SMTP**:
   - Sender email: your Gmail address · Sender name: `Think Like Me`
   - Host: `smtp.gmail.com` · Port: `465`
   - Username: your Gmail address · Password: the 16-letter app password from step 2
   - **Save**.
2. **Authentication → Emails → Templates**. Change **both** the **Magic Link** and the **Confirm signup** templates:
   - Subject: `Your Think Like Me code: {{ .Token }}`
   - Body (replace everything):
     ```html
     <h2>Your Think Like Me code</h2>
     <p>Enter this code to sign in: <strong style="font-size:24px">{{ .Token }}</strong></p>
     <p>It expires in 1 hour. If you didn't ask for it, ignore this email.</p>
     ```
   - **Save** each one.
3. **Authentication → Rate Limits** → set *emails per hour* to about `100`, then **Save**.
4. **Authentication → URL Configuration** → Site URL: `https://thinklikemechess.github.io/` (or your own domain later).
5. If you see **Email OTP length** (under Authentication → Sign In / Providers → Email), set it to `6`.

**Test it:** open `challenge.html`, enter your email, and you should get the code in under a minute. Check Spam the first time and mark it "Not spam".

## 5. Fill in `js/config.js`

```js
contactEmail: "your.email@gmail.com",
supabaseUrl: "https://abcd1234.supabase.co",
supabaseAnonKey: "eyJ...the anon public key...",
```

Commit the change. The first time someone books or signs up, FormSubmit emails you an **Activate** link. Click it once.

## 6. GitHub secrets

In your repo: **Settings → Secrets and variables → Actions → New repository secret**. Add:

| Name | Value |
| --- | --- |
| `SUPABASE_URL` | Project URL from step 3 |
| `SUPABASE_SERVICE_KEY` | service_role key from step 3 |
| `GMAIL_USER` | your Gmail address |
| `GMAIL_APP_PASSWORD` | the 16-letter app password |
| `NOTIFY_TO` | *(optional)* a different address for the emails |

## 7. Start it

1. Repo → **Actions** tab → if asked, click *I understand my workflows, go ahead and enable them*.
2. Click **Weekly puzzles and Shorts** → **Run workflow** → **Run workflow**. It takes about 10 minutes the first time (it downloads the Lichess puzzle database).
3. Also run **Puzzle Rush puzzles** once more, so it uploads the secret Ranked Rush puzzles to Supabase.
4. When it finishes:
   - `challenge.html` on your site shows today's challenge.
   - You get an email: "Your Think Like Me Shorts are ready to review".
4. Optional: click **Daily winner email** → **Run workflow** to test the evening email.

## 8. Every day: post the Short (2 minutes)

At about 7 PM Eastern you get an email: **"Today's Short (date): Mate in 3. Post at 8 PM"**.

1. On your phone, open the attached video → **Share → Save video**.
2. **YouTube app** → **+** → **Short** → pick the video → paste the **title** and **description** from the email → post at 8 PM.
3. **Instagram app** → **+** → **Reel** → pick the video → paste the **Instagram caption** → share.
4. Optional: add a trending sound in each app at low volume. Pin the "pinned comment" from the email.

**Why 8 PM?** The challenge closes at 8 PM, so the solution never goes up while people can still play.

The Sunday email also links to a **private draft** with the whole week's Shorts, if you'd rather watch them ahead of time. Don't publish that draft: it would show the answers early.

## 9. When someone wins

**Weekly Ranked Puzzle Rush:** every Monday evening the email names last week's top 2-minute score. Email them to book their free 60-minute lesson.

**Daily Challenge:**

The evening email gives the winner's name and email. Reply with a coupon:

- Stripe → *Products → Coupons* → 50% off, *once*, then send the promotion code. If you use Calendly, a Calendly discount code works too.
- Until the membership exists, a 50%-off trial or single lesson works just as well as the prize.

## 10. YouTube: daily Shorts uploaded and scheduled for you (free)

Once this is set up, the robot uploads each Short at about 6 to 9 PM with the title and description filled in, **scheduled to go public at 8:05 PM Toronto**. You get the usual email with a YouTube Studio link: check it, and do nothing if it's fine. To stop one, set it to Private.

YouTube only allows public uploads from an app after a free Google review (the "API compliance audit"). Before approval, uploads get **locked private forever**, so don't add the secrets until you're approved.

Use the **Google account that owns the Think Like Me channel** for every step, even if it isn't your website Gmail.

1. **console.cloud.google.com** → create a project `Think Like Me` → *APIs & Services → Library* → enable **YouTube Data API v3**.
2. *APIs & Services → OAuth consent screen*: External, app name `Think Like Me`, support email = your email, app domain/home page `https://thinklikemechess.github.io`, privacy policy `https://thinklikemechess.github.io/privacy.html`. Then press **Publish app** (set it to *In production*). Testing mode makes the key expire every 7 days.
3. *Credentials → Create credentials → OAuth client ID* → **Web application** → add the redirect URI `https://developers.google.com/oauthplayground` → copy the **Client ID** and **Client secret**.
4. Apply for the audit: search **"YouTube API Services Audit and Quota Extension Form"**. Say it's a personal tool that uploads one Short a day to your own channel, using your project number. Wait for Google's email (usually 2 to 6 weeks).
5. After approval: open **developers.google.com/oauthplayground** → gear icon → tick *Use your own OAuth credentials* → paste the ID and secret → in the box on the left, type `https://www.googleapis.com/auth/youtube.upload` → **Authorize APIs** → sign in and **choose the Think Like Me channel** → *Advanced → continue* if it warns → **Exchange authorization code for tokens** → copy the **Refresh token**.
6. GitHub → repo → *Settings → Secrets and variables → Actions* → add `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`.

The pinned comment can't be added by the robot. It's in the email, so paste and pin it from the YouTube app. Instagram has no free automatic posting, so keep posting Reels from your phone.

## 11. Your own website address

The site lives at **https://thinklikemechess.github.io** (repo `thinklikemechess/thinklikemechess.github.io`). To use a paid domain instead, follow the second option below.

### Options

**Free: `thinklikeme.github.io`**
1. GitHub → **+** (top right) → **New organization** → *Free* → name it `thinklikeme`. If that's taken, try `thinklikemechess`.
2. Your `Thinklikeme` repo → *Settings* → bottom → **Transfer** → to the `thinklikeme` organization.
3. In the new place, *Settings* → rename the repo to **`thinklikeme.github.io`** (exactly the organization name + `.github.io`).
4. *Settings → Pages* → Source: *Deploy from a branch* → `main` / root → Save. A few minutes later the site is at **https://thinklikeme.github.io**.
5. Re-add the secrets from step 6 if they didn't come along with the transfer.

**Paid, most professional: `thinklikeme.ca` or `thinklikemechess.com`** (a small yearly fee)
1. Buy the domain from any registrar (Cloudflare, Namecheap, Porkbun, GoDaddy…).
2. Repo *Settings → Pages → Custom domain* → type the domain → Save. GitHub shows the DNS records to add at your registrar. Tick **Enforce HTTPS** once it's ready.

**After either option**, tell the videos and descriptions the new address: repo *Settings → Secrets and variables → Actions → **Variables** tab → New variable* `SITE_URL` = `https://thinklikeme.github.io` (or your domain). No code changes are needed: all page links are relative.

---

## If something breaks

| Problem | Fix |
| --- | --- |
| No sign-in code arrives | Check step 4 (SMTP + both templates), look in Spam, wait 60 seconds before asking again |
| "Ranked puzzles are being prepared" | Run **Puzzle Rush puzzles** (needs the Supabase secrets) |
| Challenge page says "being set up" | `supabaseUrl` / `supabaseAnonKey` are missing in `js/config.js` |
| "Today's puzzles are on their way" | Run **Weekly puzzles and Shorts** manually |
| Email subject starts with **ACTION NEEDED** | Tomorrow's puzzles are missing: run the weekly workflow |
| No emails arrive | Check the Gmail secrets; look in Spam |
| No 7 PM email one day | GitHub sometimes runs scheduled jobs late. Actions → **Daily Short email** → Run workflow |
| Supabase says the project is *paused* | Free projects pause after a week with no visits. Open the Supabase dashboard and click *Restore*. The daily email job normally keeps it awake. |

## Credits

Puzzles: [Lichess open puzzle database](https://database.lichess.org/#puzzles) (public domain). Chess logic: chess.js (BSD-2). Pieces: Colin M.L. Burnett, via python-chess. Font: Montserrat (SIL Open Font License).
