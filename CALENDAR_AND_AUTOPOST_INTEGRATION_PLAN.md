# Calendar & Auto-Post Integration Plan

**Goal:** Integrate a calendar that shows the schedule of every post and automatically posts content at the scheduled time (Instagram, YouTube, LinkedIn).

---

## 1. What You Already Have

- **Google Sheet** with content calendar (e.g. Instagram / YouTube / LinkedIn tabs)
- Columns: S.No, **Date of Posting**, Content Title, Format, Reference, Final Link, Cover Photo, Description, AI Generated Posting Strategy, Status
- **AI Content Engine** that generates descriptions from media and writes them to the sheet
- **Google service account** for Sheets + Drive

---

## 2. What We Need to Add (High Level)

| # | Area | Purpose |
|---|------|--------|
| 1 | **Sheet structure** | Make sure the sheet has a clear “Date of Posting” (and optional time) and a “Posted” (or similar) column so we know what’s scheduled and what’s already posted. |
| 2 | **Schedule reader** | Code that reads the sheet and builds a list of “scheduled posts” (row + date/time + platform from tab name). |
| 3 | **Calendar view/sync** | Show the schedule in a calendar (e.g. Google Calendar) so you can see “Post: Hourly purpose – 28 Feb 12:30” etc. |
| 4 | **Scheduler / runner** | Something that runs on a schedule (e.g. every 15 min) and asks: “Is there a post due *now* (or in the last few minutes)?” |
| 5 | **Auto-posting** | For each “due” post, call the right platform (Instagram / YouTube / LinkedIn) to publish. |
| 6 | **Mark as posted** | After a successful post, update the sheet (e.g. “Posted” column or status) so we don’t post again. |

---

## 3. Detailed Integration Plan

### 3.1 Sheet Structure & Config

**Decide:**

- Which column is **“Date of Posting”** (e.g. B). Optional: which column is **“Time of Posting”** (e.g. default 9:00 AM if missing).
- Which column means **“Posted”** (e.g. M or a new column): e.g. “Yes” / “No” or a timestamp when it was posted.
- Whether **platform** comes from the **sheet tab name** (e.g. “Instagram Content Calendar” → Instagram) or from a column (e.g. “Platform”).
- **Sheet range** that includes all these columns (e.g. `Sheet1!A2:M` or per-tab range).

**Deliverables:**

- Agreed column layout (which letter = date, time, posted).
- Config (e.g. in `.env` or config) for: date column, time column, posted column, optional platform column or “use tab name”.

---

### 3.2 Schedule Reader

**Purpose:** Turn the sheet into a list of “scheduled posts” with date/time and platform.

**Steps:**

1. Read the sheet (all rows in the schedule range, or only rows that are “not yet posted”).
2. For each row:
   - Parse **Date of Posting** (e.g. “28 Feb”, “27/02/2025”, “2025-02-28”) into a date.
   - Parse **Time of Posting** if present; otherwise use a default (e.g. 9:00 AM).
   - Derive **platform** from tab name (Instagram / YouTube / LinkedIn) or from a column.
   - Attach row reference (title, format, final link, description, etc.) for posting later.
3. Return a list of “scheduled post” objects: row id, scheduled datetime, platform, content details.

**Edge cases:**

- Invalid or missing date → skip row or log warning.
- Multiple tabs → read each tab’s range and tag each row with that tab’s platform.

**Deliverable:** A module/function that, given config + sheet connection, returns “all scheduled posts” (and optionally “posts due in the next N minutes”).

---

### 3.3 Calendar View / Sync (Google Calendar)

**Purpose:** One place to see when each post is scheduled (demos, content, discussions).

**Options:**

- **A) Sync to Google Calendar**  
  - For each scheduled post, create (or update) a calendar event:  
    - Title: e.g. “Post: [Content Title]”  
    - Date/time: from Date of Posting + time  
    - Description: link to sheet row, or description text  
  - You view and edit in Google Calendar; the sheet remains the source of truth for “what to post” and “posted?”.

- **B) Only use the sheet as the calendar**  
  - No Calendar API; the scheduler reads only from the sheet. Simpler, but no calendar UI.

**If you choose A (Google Calendar):**

1. Enable **Google Calendar API** in the same Google Cloud project as your service account.
2. Create a calendar (or use primary) and get its **Calendar ID**.
3. Share that calendar with the **service account email** (e.g. `...@...iam.gserviceaccount.com`) so it can create/update events.
4. Implement “sync” logic:  
   - Read scheduled posts from the sheet (using the schedule reader).  
   - For each: create or update an event at the right date/time.  
   - Optionally: delete or cancel events for rows that were removed or marked “Posted” (so calendar stays in sync).

**Deliverables:**

- Calendar ID in config.
- Sync job/command that runs on demand (or on a schedule) to push “scheduled posts” from sheet → Google Calendar.

---

### 3.4 Scheduler / Runner

**Purpose:** Regularly check “is there a post due now?” and trigger posting.

**Options:**

- **A) Run on your machine (e.g. Windows Task Scheduler)**  
  - Every 15 minutes (or 5), run:  
    `python main.py --run-scheduler`  
  - The script: uses schedule reader → “posts due in last 15 min” → for each, call the poster and then mark as posted.

- **B) Run on a server / cloud (cron or Cloud Scheduler)**  
  - Same idea: periodic job that runs the same “run-scheduler” command.

- **C) Use a serverless timer (e.g. Google Cloud Functions on a schedule)**  
  - Timer triggers a function that runs the same logic (read sheet → due posts → post → mark posted).

**What the “run-scheduler” step must do:**

1. Load config and connect to the sheet.
2. Call the **schedule reader** to get “posts due now” (e.g. scheduled time between “now − 15 min” and “now + 2 min” to allow a bit of delay).
3. For each due post:  
   - Download media if needed (reuse your existing Drive download logic).  
   - Call the **poster** for the right platform (Instagram / YouTube / LinkedIn).  
   - On success, update the sheet (mark as **Posted**).
4. Log successes and failures.

**Deliverables:**

- A single entry point: e.g. `python main.py --run-scheduler` (or a separate script that does the same).
- Docs: how to run it every 15 min (Task Scheduler / cron / cloud).

---

### 3.5 Auto-Posting (Instagram, YouTube, LinkedIn)

**Purpose:** Actually publish the post (media + caption) at the scheduled time.

Each platform has its own API and rules. Below is what you need per platform.

#### Instagram

- **API:** Instagram Graph API (for Business/Creator accounts) or Content Publishing API.
- **Requirements:**  
  - Meta Developer App.  
  - Facebook Page connected to the Instagram account.  
  - OAuth: user logs in once; you store access token and refresh it.  
  - Permissions: `instagram_content_publish`, `pages_read_engagement`, etc.
- **Flow:**  
  - Create container (image/video + caption).  
  - Publish container (or schedule if the API allows).  
- **Limitations:**  
  - No “schedule for later” in API in some regions; you may have to post at the moment your scheduler runs.  
  - Reels/Carousel have specific formats; your “Format” column can drive which API you use.

**You need:** App ID, App Secret, Page ID, Instagram Business Account ID, long-lived user token.

#### YouTube

- **API:** YouTube Data API v3 (uploads).
- **Requirements:**  
  - Google Cloud project; YouTube API enabled.  
  - OAuth: user signs in once (same or different Google account); you store refresh token.  
  - Scopes: upload, manage, etc.
- **Flow:**  
  - Upload video (and optional thumbnail).  
  - Set title, description, visibility (public/unlisted/private), schedule (optional “publish at” time).  
- **Note:** “Schedule for later” is supported; you can set “publish at” to the scheduled time.

**You need:** OAuth client ID/secret, refresh token for the channel that will upload.

#### LinkedIn

- **API:** LinkedIn Share API (UGC posts) or Marketing API.
- **Requirements:**  
  - LinkedIn Developer App.  
  - OAuth: user authorizes once; you store access token.  
  - Permissions: `w_member_social` (and others if you need pages).
- **Flow:**  
  - Create share (text + optional link/media).  
  - Post the share (or schedule if supported by your setup).

**You need:** App ID, App Secret, OAuth tokens for the user or page.

---

### 3.6 Mark as Posted in the Sheet

**Purpose:** After a successful post, update the sheet so the scheduler doesn’t post the same row again.

**Steps:**

1. Decide the **Posted** column (e.g. column M): values like “Yes”, “No”, or a timestamp.
2. When the poster returns success for a row:  
   - Write “Yes” (or current datetime) to that row’s Posted cell.
3. Schedule reader should only return rows where Posted ≠ “Yes” (or equivalent).

**Deliverable:** Sheet writer method “mark_row_as_posted(row_index)” and its use in the scheduler step.

---

## 4. Prerequisites Checklist

- [ ] **Sheet:** Columns for Date of Posting, (optional) Time, and Posted are decided and in use.
- [ ] **Config:** Date column, time column, posted column, sheet range (and optionally platform column or “use tab name”) are documented and implemented in config.
- [ ] **Google Calendar (if used):** Calendar API enabled; Calendar ID; calendar shared with service account; sync job implemented.
- [ ] **Scheduler:** How often to run (e.g. every 15 min); where it runs (your PC, server, or cloud); entry point (e.g. `--run-scheduler`) implemented.
- [ ] **Instagram:** App created; OAuth done; token stored; posting flow implemented and tested.
- [ ] **YouTube:** OAuth done; upload + optional schedule implemented and tested.
- [ ] **LinkedIn:** App created; OAuth done; token stored; share flow implemented and tested.
- [ ] **Mark posted:** Sheet update on success; schedule reader respects “Posted” so only “not posted” rows are considered for posting.

---

## 5. Suggested Order of Work

1. **Sheet & config** – Lock column layout and config (date, time, posted, platform).
2. **Schedule reader** – Read sheet → list of scheduled posts with date/time and platform.
3. **Mark as posted** – Write “Posted” to the sheet (call it from a manual test or from the scheduler).
4. **Google Calendar sync** (optional) – Push scheduled posts to a calendar so you can see the schedule.
5. **Scheduler runner** – “Due posts” logic + loop: for each due post, call poster (stub first), then mark posted.
6. **Poster stubs** – One stub per platform (e.g. log “Would post to Instagram: …”) so the pipeline runs end-to-end.
7. **Real posting** – Replace stubs with real APIs (one platform at a time: e.g. Instagram first, then YouTube, then LinkedIn).

---

## 6. Risks & Notes

- **Tokens:** Instagram/YouTube/LinkedIn use OAuth; tokens expire. You need refresh logic and, for some platforms, re-auth if permissions change.
- **Rate limits:** Each platform has posting rate limits; the scheduler should not post too many items in a short window.
- **Media:** Your sheet has “Final Link” (Drive). The poster must get a public or temporary URL (or download and re-upload) depending on what each API accepts.
- **Formats:** Reel vs Carousel vs Image vs Video may need different API calls; your “Format” column can drive which path to use.

Use this plan as the single “all we need to do” list; implement step by step and tick off the checklist as you go.
