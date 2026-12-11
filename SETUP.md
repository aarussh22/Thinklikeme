# Think Like Me — one-time setup (about 30 minutes, $0)

After this, everything runs by itself:

| When | What happens | Who |
| --- | --- | --- |
| Every day 12:00 AM – 8:00 PM Eastern | 10 new puzzles on `challenge.html` with a live leaderboard | Automatic |
| Every day ~8:20 PM Eastern | Email to you with the winner, player count, and any problems | Automatic |
| Every Sunday morning | Next week's puzzles are picked, 7 Shorts are made, and you get an email | Automatic |
| Once a week, 15 minutes | Watch the Shorts, then schedule them in YouTube Studio for 8 PM each day | **You** |
| When someone wins | Email the winner a 50%-off coupon | **You** |

Everything uses free tiers: GitHub Pages, GitHub Actions (free for public repos), Supabase Free, Gmail, and FormSubmit.

---

## 1. Put the files on GitHub

Upload everything in this folder to your `Thinklikeme` repository, replacing the old files. The old `Challenge.html`, `mainpuzzle.html`, `js/main.js` and `js/puzzles.js` are no longer used, so delete them.

## 2. Create the free database (Supabase)

1. Go to **supabase.com** → *Start your project* → sign in with GitHub.
2. *New project*: name `thinklikeme`, pick a strong database password (save it somewhere), region **Canada (Central)** or **East US**. Plan: **Free**.
3. When it's ready, open **SQL Editor** → *New query*. Paste all of `supabase/schema.sql` and press **Run**. You should see "Success. No rows returned".
4. Open **Project Settings → API** (or *Data API*). Copy these three values:
   - **Project URL**, e.g. `https://abcd1234.supabase.co`
   - **anon public** key (long text starting with `eyJ…`). This one is safe to put on the website.
   - **service_role** key. **Keep this one secret.** It only goes into GitHub secrets (step 4), never into the website.

## 3. Fill in `js/config.js`

```js
contactEmail: "your.email@gmail.com",
supabaseUrl: "https://abcd1234.supabase.co",
supabaseAnonKey: "eyJ...the anon public key...",
```

Commit the change. The first time someone books or signs up, FormSubmit emails you an **Activate** link. Click it once.

## 4. Gmail app password (for the robot emails)

1. Your Google account → **Security** → turn on **2-Step Verification** if it's off.
2. Search for **App passwords** in your Google account settings → create one called `Think Like Me`. Copy the 16-letter password.

## 5. GitHub secrets

In your repo: **Settings → Secrets and variables → Actions → New repository secret**. Add:

| Name | Value |
| --- | --- |
| `SUPABASE_URL` | Project URL from step 2 |
| `SUPABASE_SERVICE_KEY` | service_role key from step 2 |
| `GMAIL_USER` | your Gmail address |
| `GMAIL_APP_PASSWORD` | the 16-letter app password |
| `NOTIFY_TO` | *(optional)* a different address for the emails |

## 6. Start it

1. Repo → **Actions** tab → if asked, click *I understand my workflows, go ahead and enable them*.
2. Click **Weekly puzzles and Shorts** → **Run workflow** → **Run workflow**. It takes about 10 minutes the first time (it downloads the Lichess puzzle database).
3. When it finishes:
   - `challenge.html` on your site shows today's challenge.
   - You get an email: "Your Think Like Me Shorts are ready to review".
4. Optional: click **Daily winner email** → **Run workflow** to test the evening email.

## 7. Every week: review and schedule the Shorts

1. Open the link in the Sunday email (it's a **private draft release**, so only you can see it).
2. Download the `.mp4` files and `_post.txt` files. Watch each video.
3. In **YouTube Studio** → *Create → Upload*: pick the video, paste the title and description from its `_post.txt`, and under *Visibility → Schedule* set **8:00 PM Eastern on the date in the file name**.
4. Optional: add trending music or your voice in the YouTube app before posting.

**Why 8 PM?** The challenge closes at 8 PM, so the solution never goes up while people can still play. That's also why the drafts stay private: don't publish the release or post a video early.

## 8. When someone wins

The evening email gives the winner's name and email. Reply with a coupon:

- Stripe → *Products → Coupons* → 50% off, *once*, then send the promotion code. If you use Calendly, a Calendly discount code works too.
- Until the membership exists, a 50%-off trial or single lesson works just as well as the prize.

---

## If something breaks

| Problem | Fix |
| --- | --- |
| Challenge page says "being set up" | `supabaseUrl` / `supabaseAnonKey` are missing in `js/config.js` |
| "Today's puzzles are on their way" | Run **Weekly puzzles and Shorts** manually |
| Email subject starts with **ACTION NEEDED** | Tomorrow's puzzles are missing: run the weekly workflow |
| No emails arrive | Check the Gmail secrets; look in Spam |
| Supabase says the project is *paused* | Free projects pause after a week with no visits. Open the Supabase dashboard and click *Restore*. The daily email job normally keeps it awake. |

## Credits

Puzzles: [Lichess open puzzle database](https://database.lichess.org/#puzzles) (public domain). Chess logic: chess.js (BSD-2). Pieces: Colin M.L. Burnett, via python-chess. Font: Montserrat (SIL Open Font License).
