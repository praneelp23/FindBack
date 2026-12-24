# FindBack

An independent campus lost-and-found project by **Praneel P · RVCE CSE · 2nd Sem**. Contact [purushothampraneel@gmail.com](mailto:purushothampraneel@gmail.com).

Scout turns a description or photo into an editable report. A student can check potential matches, exchange private messages after a claim is accepted and mark an item returned. Only confirmed reports become visible to other signed-in members. This is a student prototype.

## Set up the server

1. Create a [Google OAuth web client](https://console.cloud.google.com/auth/clients). Add the exact redirect URI `http://127.0.0.1:8000/auth/google` for local testing and `https://YOUR-PRODUCTION-HOST/auth/google` for hosting. In testing mode add authorized RVCE test users. Google must return a verified address ending in @rvce.edu.in and the Workspace domain rvce.edu.in.
2. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your server environment. Set APP_URL to the exact public HTTPS origin without a path when hosted. Keep all credentials out of source control.
3. Set GEMINI_API_KEY from [Google AI Studio](https://aistudio.google.com/apikey). Gemini is automatically enabled when configured. GEMINI_MODEL optionally overrides model discovery. Google processes search messages, current draft details and newly attached search photos. Inbox messages are excluded. The prototype limits AI attempts to 30 per hour per process. Configure provider quotas before public use. If Google is unavailable the app warns you and uses local search.
4. For direct stars create a [GitHub App](https://github.com/settings/apps/new) with **Account permissions → Starring → Read and write**. Set its callback to `https://YOUR-PRODUCTION-HOST/auth/github`. Disable webhooks. Set GH_APP_ID to the **client ID** and GH_APP_SECRET to its client secret. Users explicitly click Star and authorize GitHub. The server uses the user token once and does not save it. Without this configuration the button opens the repository for manual starring.
5. On Vercel use FastAPI with Python 3.12. Connect a persistent PostgreSQL database such as Neon via Storage and set DATABASE_URL to its pooled TLS connection URI. Use a new database. Add the variables above to Production in Settings → Environment Variables and redeploy. The schema is initialized automatically. Without DATABASE_URL the Vercel entry point shows only a setup notice and login page.

## Run locally

Install 64-bit Python 3.12, configure the Google environment variables above and run start-windows.bat or `sh start-mac-linux.sh`. You can also install requirements.txt in a virtual environment and run `python launch.py`. Open http://127.0.0.1:8000 and choose Register first. Local data defaults to data/board.sqlite3. Use a fresh database for this account-based version. Old anonymous reports cannot be linked automatically.

## Test the flow

Use two distinct RVCE accounts. Post a found report with samples/9.jpg. From the other account search with samples/13.jpg and send a fictional private detail. Check the first inbox, accept, arrange a safe handoff at a staffed desk and mark the report returned. Inboxes refresh every seven seconds while visible.

The local DINOv2 model compares images. Results are clues, never proof of ownership. Keep ID cards, identifying marks and contact information out of searches. The server stores account email and Google subject, and issues revocable seven-day sessions. Reports and related messages expire after 30 days with periodic cleanup. Server operators can read messages. Before campus rollout add moderation, distributed quotas and a data deletion policy.

Run `python -m pip install httpx==0.28.1` and `python -m unittest discover -s tests -p verify.py -v`. Tests use temporary SQLite by default and mock external accounts, stars and Gemini. Set TEST_DATABASE_URL only to a disposable PostgreSQL database. See [credits](CREDITS.md) for model and asset licenses.

Set LINKEDIN_URL to the creator’s full https://www.linkedin.com/in/ profile URL to display it beside Gmail and Report a bug. GitHub Stars work before or after campus login. If the GitHub App is unconfigured the Star button shows a manual repository link.
