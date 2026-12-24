# FindBack

[Open FindBack](https://findback-rvce.vercel.app/) · [Download the captioned demo (MP4)](https://github.com/praneelp23/FindBack/raw/refs/heads/main/docs/FindBack-demo.mp4) · [Report a bug](https://github.com/praneelp23/FindBack/issues/new)

A student finds a pair of shoes near the library. The owner has a photo taken from another angle. **FindBack helps them find each other without posting a phone number or revealing the detail that proves ownership.**

The live app requires a verified **@rvce.edu.in** Google Workspace account. Anyone can [view the walkthrough](docs/FindBack-demo.mp4) without signing in to FindBack. It uses fictional accounts, simulated Google sign-in and real local image matching. No Gemini requests or student records were used in the recording.

![Scout suggests a found report for orange running shoes based on a different photo, a similar description and the same area.](docs/match.png)

## From search to return

1. **Register** with your college email and verify it with the same Google account. Returning users can choose **Log in**.
2. **Tell Scout** what you lost or found and where. Add a photo if available. Leave one identifying detail out of the description and photo.
3. **Review possible matches.** If nothing fits, review the draft and confirm before publishing. Check **My reports** for leads later.
4. **Check ownership privately.** The claimant answers a question about the item. The reporter reviews the answer in **Inbox** before opening a conversation.
5. **Meet at a staffed campus desk.** After the handoff, mark the item returned to close the conversation and remove it from active search.

## How matching works

The browser sends searches to a Python FastAPI server. A DINOv2 model running through ONNX Runtime turns photos into vectors. The server compares their cosine similarity and considers text and location clues. A match is a lead. Only the people involved can verify ownership.

With a Gemini key configured, Scout can interpret messages and photos to help prepare a structured draft. If Gemini is unavailable, local search remains available. The inbox checks for updates every seven seconds while visible.

## Run locally

Use 64-bit Python 3.12. Clone the repository and install dependencies.

```sh
git clone https://github.com/praneelp23/FindBack.git
cd FindBack
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` instead of the source command.

Create a [Google OAuth web client](https://console.cloud.google.com/auth/clients) and register the exact redirect URI `http://127.0.0.1:8000/auth/google`. If the consent screen is in testing mode, add eligible test users. Set the following in the server environment before starting. Never commit credentials.

| Variable | Purpose |
| --- | --- |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Required for registration and sign-in. The server checks the verified email and Google Workspace domain. |
| `APP_URL` | Public origin without a trailing slash. Defaults locally to `http://127.0.0.1:8000`. |
| `DATABASE_URL` or `FINDBACK_DB_DATABASE_URL` | Pooled PostgreSQL connection with TLS for Vercel. Locally, omit both to use SQLite at `data/board.sqlite3`. |
| `GEMINI_API_KEY` | Optional [Google AI Studio key](https://aistudio.google.com/apikey) for Gemini assistance. |
| `GEMINI_MODEL` | Optional model override. |

Run `python launch.py` and open [the local app](http://127.0.0.1:8000). Press Enter at the key prompt for local search.

## Deploy on Vercel

Import the repository as a FastAPI project. Connect an empty PostgreSQL database such as Neon and set the production variables above. The app initializes its schema automatically. Register the production callback in Google Cloud, then redeploy after changing environment variables.

For the current deployment, the origin is **https://findback-rvce.vercel.app** and the callback is `https://findback-rvce.vercel.app/auth/google`. Use your own host for a separate deployment.

## Verify the workflow

```sh
python -m pip install httpx==0.28.1
python -m unittest discover -s tests -p verify.py -v
```

Tests use temporary SQLite and mock external services. Only set `TEST_DATABASE_URL` to a disposable PostgreSQL database. To reproduce the demo on a test instance, post `samples/9.jpg` as found, search with `samples/13.jpg` from a second account, submit a private detail, accept the claim and complete the return.

## Privacy and limitations

- Keep ID cards, phone numbers and private proof out of searches. When enabled, Gemini receives search messages, draft details and new search photos.
- The server stores account emails and Google identifiers. Sessions are revocable and last seven days. Reports and related messages expire after 30 days through periodic cleanup.
- Server operators can read messages. This independent student prototype still needs moderation, distributed rate limits and a deletion policy before broader rollout.

Built by **Praneel P** · [LinkedIn](https://www.linkedin.com/in/pranneell23/) · [Email](mailto:purushothampraneel@gmail.com) · [Model, photo and font credits](CREDITS.md)
