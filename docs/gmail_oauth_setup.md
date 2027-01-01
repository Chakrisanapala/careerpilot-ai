# Google Cloud Console & Gmail OAuth 2.0 Setup Guide

CareerPilot AI never asks for or stores your Gmail password. It uses Google OAuth 2.0 with the **minimum required initial scope** (`https://www.googleapis.com/auth/gmail.send`).

## Step 1: Create a Google Cloud Project & Enable Gmail API
1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g., `CareerPilot-AI-Local`).
3. Navigate to **APIs & Services → Library**.
4. Search for **Gmail API** and click **Enable**.

## Step 2: Configure the OAuth Consent Screen
1. Navigate to **APIs & Services → OAuth consent screen**.
2. Choose **External** (for personal `@gmail.com` accounts).
3. Fill in the app name (`CareerPilot AI Local`), support email, and developer email.
4. Under **Data Access / Scopes**, add:
   - `https://www.googleapis.com/auth/gmail.send`
   - `https://www.googleapis.com/auth/userinfo.email`
   - *(Optional, only if you plan to authorize reply tracking separately)* `https://www.googleapis.com/auth/gmail.readonly`
5. While in **Testing** mode, add your Gmail address under **Test users**.

## Step 3: Create OAuth 2.0 Client Credentials
1. Navigate to **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
2. Select **Web application**.
3. Name it `CareerPilot AI Desktop Local`.
4. Under **Authorized redirect URIs**, add:
   ```
   http://localhost:8000/api/v1/gmail/callback
   ```
5. Copy the generated **Client ID** and **Client Secret**.

## Step 4: Generate Encryption Key & Update `.env`
Generate a persistent Fernet encryption key (required so encrypted OAuth tokens survive restarts):
```powershell
backend\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Add to `.env`:
```env
TOKEN_ENCRYPTION_KEY=<your-generated-fernet-key>
GOOGLE_CLIENT_ID=<your-client-id>.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<your-client-secret>
GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/gmail/callback
GMAIL_DRY_RUN=false
```

## Step 5: Connect & Approve Safely
1. Restart the backend.
2. Open `http://localhost:5173/gmail` and click **Connect Gmail (gmail.send only)**.
3. Reply tracking (`gmail.readonly`) is **not requested initially**; you can authorize it later using the separate upgrade button.
4. No email is ever sent automatically — every email requires explicit user approval and send confirmation in **Application Queue**.
