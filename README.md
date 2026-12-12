# VEYRA

**VEYRA** is a full-stack AI character conversation platform with persistent long-term memory, streaming responses, and a custom Character Studio.

**Live App:** [https://veyra-neel.vercel.app](https://veyra-neel.vercel.app)

<!-- Add a screenshot or 60-second demo GIF here once UI polish is complete -->

---

## Features

- **Streaming AI Conversations:** Real-time token-by-token replies powered by Google Gemini through an OpenAI-compatible backend client.
- **Persistent Conversation Memory:** Automatic rolling conversation summaries keep characters consistent across long chats.
- **Character Studio:** Create, customize, favorite, and discover public or private AI characters with distinct personalities, backgrounds, and speaking styles, backed by dynamic colored initial avatar fallbacks.
- **Safety First:** Hard-coded crisis safety rules step out of character immediately and surface real helpline resources if a user mentions self-harm.
- **Resilient Free-Tier UX:** Skeleton loading states, a cold-start wake-up indicator for Render sleep delays, and one-tap retry handling.
- **Customization & Privacy:** Light/dark theme modes, accent tones, chat density settings, full JSON data export (`veyra-data-export.json`), and self-service account deletion.
- **Security:** Salted password hashing, HttpOnly session cookies, CSRF protection routed as first-party through a Next.js API proxy, strict Content Security Policy (CSP) headers, and per-user data ownership checks.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS |
| **Backend** | Python, FastAPI, Uvicorn |
| **AI Model** | Google Gemini API (via OpenAI-compatible endpoint) |
| **Database** | Neon PostgreSQL |
| **Hosting** | Vercel (Frontend + `/api/*` Proxy), Render (Backend API) |

---

## Architecture

```text
Browser (Next.js App on Vercel — veyra-neel.vercel.app)
   │
   │  Same-Origin HTTPS (/api/* Next.js Rewrite Proxy + Session & CSRF Cookies)
   ▼
FastAPI Backend (Render)
   ├──► Auth, CSRF Validation, Rate Limiting & Prompt Builder
   ├──► Neon PostgreSQL (Users, Characters, Messages, Memory Summaries)
   └──► Google Gemini API (Streaming Replies & Memory Summarization)
```

---

## Environment Variables

Store secrets only in your hosting provider's environment settings—never commit them to Git.

### Backend (`Render`)
- `DATABASE_URL` — Neon PostgreSQL connection string
- `OPENAI_API_KEY` — API key for the LLM provider (Google Gemini)
- `OPENAI_BASE_URL` — Provider base URL (Gemini OpenAI-compatible endpoint)
- `OPENAI_MODEL` — Active chat model name
- `FRONTEND_URLS` — Allowed frontend origin (`https://veyra-neel.vercel.app`)
- `COOKIE_SECURE` — Set `true` in production HTTPS
- `COOKIE_SAMESITE` — Cookie SameSite policy (`lax` or `none`)
- `ENABLE_MODERATION` — Toggle content moderation checks
- `BETA_INVITE_CODE` — Optional invite code for restricted signups

### Frontend (`Vercel`)
- `NEXT_PUBLIC_API_URL` — Public API base URL (`https://veyra-neel.vercel.app`, routed via Next.js `/api/*` rewrites)
- `NEXT_PUBLIC_SITE_URL` — Live frontend URL for metadata and OpenGraph tags (`https://veyra-neel.vercel.app`)
- `NEXT_PUBLIC_CONTACT_EMAIL` — Support email shown on legal and login pages
- `NEXT_PUBLIC_OPERATOR_NAME` — Operator name shown in Terms and Privacy pages

---

## Known Limitations & Roadmap

- **Render Free-Tier Cold Starts:** The first request after inactivity can take 20–45 seconds while the backend wakes up (mitigated with a wake-up notice and retry flow on Discover).
- **Persistent Avatar Storage:** Migrating custom character image uploads to persistent object storage (Cloudinary / Vercel Blob) alongside colored initial fallbacks.
- **Email Password Reset:** Moving from manual beta recovery to automated email resets.
- **Moderation & Memory UI:** Adding Gemini-backed moderation for public characters and a UI for users to view or clear character memories.
- **PWA Support:** Making VEYRA installable on mobile home screens.

---

## What I Learned

- Solving mobile Safari third-party cookie and CSRF handshake issues by routing Vercel frontend API calls to a Render FastAPI backend through a Next.js rewrite proxy.
- Designing layered system prompts that balance character voice consistency, natural pacing, long-term memory injection, and hard safety overrides.
- Deploying, debugging, and iterating on a full-stack production web application end-to-end.
